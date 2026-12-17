"""MQTT 3.1.1 (nur Senden, QoS 0) mit der Standardbibliothek.

Jeder Wert bekommt ein eigenes Thema. Verbindung und alle Sendungen laufen in
einem Faden. <basis>/status meldet online/offline (Last Will).
"""

import re
import select
import socket
import struct
import threading
import time
import uuid

from .daten import ansicht
from .speicher import EingabeFehler

# Thema -> (Anzeigename, Weg in der Ansicht)
THEMEN = {
    "fahrzeug/name": ("Fahrzeugname", "name"),
    "akku/ladestand": ("Ladestand in %", "soc"),
    "akku/reichweite_km": ("Reichweite in km", "reichweite_km"),
    "akku/energie_kwh": ("Energieinhalt in kWh", "akku.energie_kwh"),
    "akku/temperatur_min": ("Akkutemperatur min. in °C", "akku.temp_min"),
    "akku/temperatur_max": ("Akkutemperatur max. in °C", "akku.temp_max"),
    "bordnetz/spannung_v": ("12-V-Spannung", "akku.bordnetz_v"),
    "kilometerstand": ("Kilometerstand", "km_stand"),
    "laden/zustand": ("Ladezustand", "laden.zustand"),
    "laden/aktiv": ("Lädt gerade", "laden.laeuft"),
    "laden/leistung_kw": ("Ladeleistung in kW", "laden.leistung_kw"),
    "laden/tempo_kmh": ("Ladetempo in km/h", "laden.tempo_kmh"),
    "laden/restzeit_min": ("Restzeit in Minuten", "laden.restzeit_min"),
    "laden/art": ("Ladeart (AC/DC)", "laden.art"),
    "laden/stecker": ("Stecker eingesteckt", "laden.stecker"),
    "laden/stecker_verriegelt": ("Stecker verriegelt", "laden.stecker_verriegelt"),
    "laden/ziel": ("Ladeziel in %", "laden.ziel"),
    "laden/schonmodus": ("Akku-Schonmodus", "laden.schonmodus"),
    "schloss/verriegelt": ("Verriegelt", "schloss.verriegelt"),
    "schloss/tueren_zu": ("Türen zu", "schloss.tueren_zu"),
    "schloss/fenster_zu": ("Fenster zu", "schloss.fenster_zu"),
    "schloss/kofferraum_zu": ("Kofferraum zu", "schloss.kofferraum_zu"),
    "schloss/haube_zu": ("Haube zu", "schloss.haube_zu"),
    "klima/zustand": ("Klimatisierung", "klima.zustand"),
    "klima/innentemperatur": ("Innentemperatur in °C", "klima.innen"),
    "klima/aussentemperatur": ("Außentemperatur in °C", "klima.aussen"),
    "klima/scheibenheizung": ("Scheibenheizung", "klima.scheiben"),
    "wartung/inspektion_tage": ("Inspektion in Tagen", "wartung.inspektion_tage"),
    "wartung/inspektion_km": ("Inspektion in km", "wartung.inspektion_km"),
    "abfrage/zeit": ("Letzter Abruf (Unix-Zeit)", "abfrage.zeit"),
    "abfrage/fahrzeug_zeit": ("Letzte Meldung des Autos (Unix-Zeit)", "stand_fahrzeug"),
    "abfrage/ok": ("Letzter Abruf erfolgreich", "abfrage.ok"),
}
STANDARD_AUS = []
ERNEUT = 60      # Sekunden, nach denen alles noch einmal gesendet wird


class MqttFehler(Exception):
    pass


def _text(s):
    b = s.encode("utf-8")
    return struct.pack(">H", len(b)) + b


def _paket(kopf, rumpf):
    n, laenge = len(rumpf), bytearray()
    while True:
        d, n = n % 128, n // 128
        laenge.append(d | (0x80 if n else 0))
        if not n:
            return bytes([kopf]) + bytes(laenge) + rumpf


class Verbindung:
    def __init__(self, host, port, client_id, benutzer, passwort, will_thema):
        self.sock = socket.create_connection((host, port), timeout=5)
        try:
            schalter = 0x02 | 0x04 | 0x20          # saubere Sitzung, Last Will mit Retain
            inhalt = _text(client_id) + _text(will_thema) + _text("offline")
            if benutzer:
                schalter |= 0x80
                inhalt += _text(benutzer)
                if passwort:
                    schalter |= 0x40
                    inhalt += _text(passwort)
            self.sock.sendall(_paket(0x10, _text("MQTT") + bytes([4, schalter, 0, 60]) + inhalt))
            antwort = b""
            while len(antwort) < 4:
                teil = self.sock.recv(4 - len(antwort))
                if not teil:
                    raise MqttFehler("Broker hat die Verbindung geschlossen")
                antwort += teil
            if antwort[0] != 0x20:
                raise MqttFehler("Ungültige Antwort vom Broker")
            if antwort[3]:
                gruende = {4: "Benutzername oder Passwort falsch", 5: "Nicht autorisiert"}
                raise MqttFehler(gruende.get(antwort[3], f"Verbindung abgelehnt (Code {antwort[3]})"))
        except BaseException:
            self.sock.close()
            raise
        self.gesendet_um = time.monotonic()

    def senden(self, thema, wert, retain):
        self.sock.sendall(_paket(0x31 if retain else 0x30, _text(thema) + wert.encode("utf-8")))
        self.gesendet_um = time.monotonic()

    def pflegen(self):
        if select.select([self.sock], [], [], 0)[0] and not self.sock.recv(256):
            raise MqttFehler("Broker hat die Verbindung getrennt")
        if time.monotonic() - self.gesendet_um > 30:
            self.sock.sendall(b"\xc0\x00")
            self.gesendet_um = time.monotonic()

    def schliessen(self, sauber=True):
        try:
            if sauber:
                self.sock.sendall(b"\xe0\x00")
        except OSError:
            pass
        self.sock.close()


def thema(basis, name):
    return f"{basis}/{name}" if basis else name


def _wert_text(wert):
    if wert is None:
        return None
    if isinstance(wert, bool):
        return "1" if wert else "0"
    if isinstance(wert, float) and wert.is_integer():
        return str(int(wert))
    return str(wert)


class Mqtt:
    STANDARD = {"aktiv": False, "host": "", "port": 1883, "benutzer": "", "passwort": "",
                "basis": "cupra", "retain": True, "aus": STANDARD_AUS}

    def __init__(self, speicher, abfrage):
        self.speicher, self.abfrage = speicher, abfrage
        self.sperre = threading.RLock()
        self.konfig = dict(self.STANDARD, aus=list(STANDARD_AUS))
        geladen = speicher.lesen("mqtt.json", {})
        if isinstance(geladen, dict):
            self.konfig.update({k: v for k, v in geladen.items() if k in self.STANDARD})
        self.zustand = {"verbunden": False, "fehler": "", "gesendet": 0}
        self.client_id = "cupra-dashboard-" + uuid.uuid4().hex[:8]
        self.ende, self.neu, self.wecker = threading.Event(), threading.Event(), threading.Event()
        self.faden = None

    # ---------------------------------------------------------------- Werte
    def werte(self):
        """Alle Themen mit aktuellem Text (None = unbekannt)."""
        with self.abfrage.sperre:
            s = self.abfrage.stand
            if not s["werte"]:
                return dict.fromkeys(THEMEN)
            a = ansicht(s["werte"])
            a["name"] = s["name"]
            a["abfrage"] = {"zeit": round(s["abruf"]) if s["abruf"] else None,
                            "ok": not s["fehler"] if s["abruf"] or s["fehler"] else None}
        if a["stand_fahrzeug"]:
            a["stand_fahrzeug"] = round(a["stand_fahrzeug"])
        ergebnis = {}
        for name, (_, weg) in THEMEN.items():
            wert = a
            for teil in weg.split("."):
                wert = wert[teil]
            ergebnis[name] = _wert_text(wert)
        return ergebnis

    # ---------------------------------------------------------------- Einstellungen
    def oeffentlich(self):
        with self.sperre:
            k = {n: w for n, w in self.konfig.items() if n not in ("passwort", "aus")}
            k["passwort_da"] = bool(self.konfig["passwort"])
            aus = set(self.konfig["aus"])
        werte = self.werte()
        return {"konfig": k, "zustand": dict(self.zustand),
                "themen": [{"thema": n, "voll": thema(k["basis"], n), "name": THEMEN[n][0],
                            "wert": werte[n], "senden": n not in aus} for n in THEMEN]}

    def aendern(self, d):
        host = str(d.get("host") or "").strip()
        basis = str(d.get("basis") or "").strip().strip("/")
        benutzer = str(d.get("benutzer") or "")
        passwort = str(d.get("passwort") or "")
        aktiv, retain, port = d.get("aktiv") is True, d.get("retain") is True, d.get("port")
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise EingabeFehler("Der Port liegt zwischen 1 und 65535.")
        if host and not re.fullmatch(r"[A-Za-z0-9._:\-]{1,253}", host):
            raise EingabeFehler("Die Broker-Adresse ist ungültig (nur Name oder IP, ohne mqtt://).")
        if aktiv and not host:
            raise EingabeFehler("Bitte die Adresse des Brokers eintragen.")
        if re.search(r"[+#\x00-\x1f]", basis) or len(basis) > 100:
            raise EingabeFehler("Im Basis-Thema sind + und # nicht erlaubt.")
        if len(benutzer) > 100 or len(passwort) > 200:
            raise EingabeFehler("Benutzername oder Passwort ist zu lang.")
        with self.sperre:
            alt = self.konfig
            if not passwort and benutzer:
                # Gespeichertes Passwort nie an einen anderen Broker schicken.
                if alt["passwort"] and (host, port, benutzer) != (alt["host"], alt["port"], alt["benutzer"]):
                    raise EingabeFehler("Broker oder Benutzer geändert: bitte das Passwort neu eingeben.")
                passwort = alt["passwort"]
            self.konfig = dict(alt, aktiv=aktiv, host=host, port=port, benutzer=benutzer,
                               passwort=passwort if benutzer else "", basis=basis, retain=retain)
            self.speicher.schreiben("mqtt.json", self.konfig)
        self.neu.set()
        self.wecker.set()

    def auswaehlen(self, namen, senden):
        if not isinstance(namen, list) or not isinstance(senden, bool):
            raise EingabeFehler("Ungültige Anfrage.")
        namen = [n for n in namen if isinstance(n, str) and n in THEMEN]
        with self.sperre:
            aus = set(self.konfig["aus"])
            aus = aus - set(namen) if senden else aus | set(namen)
            self.konfig = dict(self.konfig, aus=sorted(aus))
            self.speicher.schreiben("mqtt.json", self.konfig)
        self.wecker.set()

    # ---------------------------------------------------------------- Faden
    def _bedienen(self, v, k):
        """Sendet über eine stehende Verbindung, bis Ende oder neue Einstellungen."""
        basis, retain = k["basis"], k["retain"]
        gesendet, voll_um = {}, 0.0
        v.senden(thema(basis, "status"), "online", True)
        self.zustand.update(verbunden=True, fehler="")
        # Früher gespeicherte Werte abgewählter Themen beim Broker löschen.
        for name in self.konfig["aus"]:
            v.senden(thema(basis, name), "", True)
        aus_vorher = set(self.konfig["aus"])
        while not self.ende.is_set() and not self.neu.is_set():
            aus = set(self.konfig["aus"])
            for name in aus - aus_vorher:
                v.senden(thema(basis, name), "", True)
                gesendet.pop(name, None)
            aus_vorher = aus
            if time.monotonic() - voll_um >= ERNEUT:
                voll_um, alles = time.monotonic(), True
            else:
                alles = False
            for name, wert in self.werte().items():
                if name in aus:
                    continue
                if wert is None:
                    if gesendet.pop(name, None) is not None:   # Wert ist weggefallen
                        v.senden(thema(basis, name), "", retain)
                elif alles or gesendet.get(name) != wert:
                    v.senden(thema(basis, name), wert, retain)
                    gesendet[name] = wert
                    self.zustand["gesendet"] += 1
            v.pflegen()
            self.wecker.wait(1)
            self.wecker.clear()
        # Geordnet beenden; bei geändertem Ziel die gespeicherten Werte entfernen.
        neu = self.konfig
        if retain and self.neu.is_set() and (
                not neu["retain"] or (neu["host"], neu["port"], neu["basis"]) != (k["host"], k["port"], basis)):
            for name in gesendet:
                v.senden(thema(basis, name), "", True)
        v.senden(thema(basis, "status"), "offline", True)

    def _schleife(self):
        pause = 2
        while not self.ende.is_set():
            self.neu.clear()
            with self.sperre:
                k = dict(self.konfig)
            if not k["aktiv"] or not k["host"]:
                self.zustand.update(verbunden=False, fehler="")
                self.wecker.wait(5)
                self.wecker.clear()
                continue
            v = None
            try:
                v = Verbindung(k["host"], k["port"], self.client_id, k["benutzer"], k["passwort"],
                               thema(k["basis"], "status"))
                pause = 2
                self._bedienen(v, k)
                v.schliessen()
                v = None
            except (OSError, MqttFehler, UnicodeError) as fehler:
                self.zustand.update(verbunden=False, fehler=str(fehler) or type(fehler).__name__)
            finally:
                if v:
                    v.schliessen(sauber=False)       # Broker sendet dann den Last Will
                self.zustand["verbunden"] = False
            if not self.neu.is_set() and not self.ende.is_set():
                self.wecker.wait(pause)
                self.wecker.clear()
                pause = min(pause * 2, 60)

    def start(self):
        self.faden = threading.Thread(target=self._schleife, daemon=True)
        self.faden.start()

    def stopp(self):
        self.ende.set()
        self.wecker.set()
        if self.faden:
            self.faden.join(timeout=8)

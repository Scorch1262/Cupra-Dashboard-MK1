"""Regelmäßiger Abruf vom Portal, Import von Dateien und Verlauf."""

import threading
import time

from . import daten
from .portal import Portal, PortalFehler, entpacken
from .speicher import VERLAUF_TAGE, EingabeFehler

MINDESTABSTAND = 120       # Sekunden zwischen zwei Abrufen, auch beim Knopf
ERSTABRUF = 96             # höchstens so viele alte Pakete nachholen (etwa 24 Stunden)
MAX_DATEI = 20 * 1024 * 1024


class Abfrage:
    def __init__(self, speicher, portal=Portal, uhr=time.time):
        self.speicher, self.portal_klasse, self.uhr = speicher, portal, uhr
        self.sperre = threading.RLock()
        self.wecker = threading.Event()
        self.ende = False
        self.faden = None
        self.generation = 0
        self.laeuft = False
        self.portal = None
        self.import_meldung = ""
        self.import_ordner = speicher.ordner / "import"
        self.import_ordner.mkdir(exist_ok=True)
        self._laden()

    # ---------------------------------------------------------------- Zustand
    def _leer(self):
        return {"konto": [self.speicher.konfig["email"], self.speicher.konfig["vin"]], "vin": "", "name": None,
                "werte": {}, "gesehen": [], "abruf": None, "versuch": None, "naechste": None,
                "fehler": None, "fehlerart": None, "fehlerzahl": 0, "hinweis": None}

    def _laden(self):
        self.stand = self._leer()
        alt = self.speicher.lesen("stand.json", {})
        if isinstance(alt, dict) and alt.get("konto") == self.stand["konto"]:
            self.stand.update({k: v for k, v in alt.items() if k in self.stand})
        verlauf = self.speicher.lesen("verlauf.json", {})
        passt = isinstance(verlauf, dict) and verlauf.get("vin") == self.stand["vin"]
        self.verlauf = verlauf.get("punkte", []) if passt else []

    def _sichern(self):
        self.speicher.schreiben("stand.json", self.stand)

    def eingerichtet(self):
        k = self.speicher.konfig
        return bool(k["email"] and k["passwort"])

    def neu_einrichten(self, anders):
        with self.sperre:
            if anders:
                self.generation += 1
                self.portal = None
                k = self.speicher.konfig
                behalten = not k["vin"] or k["vin"] == self.stand["vin"]
                neu = self._leer()
                if behalten:     # gleiches Auto: Werte und Verlauf bleiben
                    neu.update({n: self.stand[n] for n in ("vin", "name", "werte", "gesehen", "versuch")})
                else:
                    self.verlauf = []
                    self.speicher.schreiben("verlauf.json", {"vin": "", "punkte": []})
                self.stand = neu
            self._sichern()
        self.wecker.set()

    # ---------------------------------------------------------------- Planung
    def naechste(self):
        with self.sperre:
            if not self.eingerichtet() or self.stand["fehlerart"] == "zugang":
                return None
            jetzt = self.uhr()
            geplant = self.stand["naechste"]
            if geplant is None or geplant > jetzt + 7200:       # Uhr verstellt
                return jetzt
            return geplant

    def anfordern(self):
        with self.sperre:
            if not self.eingerichtet():
                return "Bitte zuerst unter Einstellungen E-Mail und Passwort eintragen."
            if self.stand["fehlerart"] == "zugang":
                return self.stand["fehler"]
            jetzt = self.uhr()
            frei = (self.stand["versuch"] or 0) + MINDESTABSTAND
            if self.stand["fehlerart"] in ("limit", "ablauf", "zustimmung"):
                frei = max(frei, self.stand["naechste"] or 0)
            self.stand["naechste"] = max(jetzt, frei)
            warten = int(self.stand["naechste"] - jetzt)
        self.wecker.set()
        return f"Vorgemerkt – Abruf in {warten} s." if warten > 1 else "Abruf läuft …"

    # ---------------------------------------------------------------- Abruf
    def einmal(self):
        with self.sperre:
            if not self.eingerichtet():
                return
            generation = self.generation
            k = dict(self.speicher.konfig)
            self.stand["versuch"] = self.uhr()
            self.stand["naechste"] = self.uhr() + k["intervall"] * 60
            self.laeuft = True
            self._sichern()
        try:
            self._abrufen(k, generation)
        except PortalFehler as fehler:
            self._fehler(fehler, generation)
        except Exception as fehler:        # der Abfragefaden darf nie sterben
            self._fehler(PortalFehler("portal", f"Unerwarteter Fehler: {type(fehler).__name__}"), generation)
        finally:
            self.laeuft = False

    def _fehler(self, fehler, generation):
        with self.sperre:
            if generation != self.generation:
                return
            s = self.stand
            s["fehlerzahl"] += 1
            s["fehler"], s["fehlerart"] = str(fehler), fehler.art
            if fehler.art == "limit":
                pause = max(fehler.warten or 900, 300)
            elif fehler.art in ("ablauf", "zustimmung"):
                pause = 3600
            else:
                pause = min(3600, 120 * 2 ** min(s["fehlerzahl"] - 1, 5))
            s["naechste"] = self.uhr() + pause
            if fehler.art != "netz":
                self.portal = None
            self._sichern()

    def _abrufen(self, k, generation):
        neue_sitzung = self.portal is None
        if neue_sitzung:
            self.portal = self.portal_klasse(k["email"], k["passwort"])
        portal = self.portal
        vin, name = k["vin"] or self.stand["vin"], self.stand["name"]
        if neue_sitzung or not vin:
            vins = portal.fahrzeuge()
            if not vins:
                raise PortalFehler("portal", "Im Portal ist noch kein Fahrzeug mit diesem Konto verbunden.")
            if k["vin"] and k["vin"] not in vins:
                raise PortalFehler("portal", "Die eingetragene VIN ist in diesem Konto nicht vorhanden.")
            vin = k["vin"] or (vin if vin in vins else vins[0])
            try:
                name = portal.spitzname(vin) or name
            except PortalFehler as fehler:
                if fehler.art != "portal":
                    raise
        # Jedes Mal neu fragen: eine neu angelegte Anforderung hat eine neue Kennung.
        kennung = portal.datenauftrag(vin)
        if kennung is None:
            raise PortalFehler("portal", "Im Portal läuft noch keine Datenanforderung für das Auto "
                                         "(siehe Einstellungen, Schritt 2).")
        liste = sorted(portal.liste(vin, kennung), key=lambda e: (str(e.get("createdOn") or ""), e["name"]))
        gesehen = set(self.stand["gesehen"]) if vin == self.stand["vin"] else set()
        neu = [e for e in liste if e["name"] not in gesehen and not e["name"].endswith("_no_content_found.zip")]
        gesehen.update(e["name"] for e in neu[:-ERSTABRUF])     # zu alte überspringen
        pakete, kaputt, abbruch = [], [], None
        for eintrag in neu[-ERSTABRUF:]:
            try:
                for satz in portal.laden(vin, kennung, eintrag["name"]):
                    pakete.append((satz, daten.zeitstempel(eintrag.get("createdOn")), eintrag["name"]))
            except PortalFehler as fehler:
                if fehler.art != "portal":
                    abbruch = fehler      # bereits Geladenes trotzdem übernehmen
                    break
                kaputt.append(eintrag["name"])
            gesehen.add(eintrag["name"])
        with self.sperre:
            if generation != self.generation:
                return                # Einstellungen wurden währenddessen geändert
            s = self.stand
            if vin != s["vin"]:
                self._anderes_auto(vin)
            self._einpflegen(pakete)
            s["name"] = name
            s["gesehen"] = [e["name"] for e in liste if e["name"] in gesehen]
            self._sichern()
            if abbruch:
                raise abbruch
            s.update(abruf=self.uhr(), fehler=None, fehlerart=None, fehlerzahl=0,
                     hinweis=f"{len(kaputt)} Datenpaket(e) waren nicht lesbar." if kaputt else
                     (None if s["werte"] else "Noch keine Daten: Das erste Paket kann etwas dauern."))
            self._sichern()

    def _anderes_auto(self, vin):
        if self.stand["vin"]:
            self.stand.update(werte={}, gesehen=[], name=None)
            self.verlauf = []
        self.stand["vin"] = vin

    def _einpflegen(self, pakete):
        """Pakete zeitlich geordnet übernehmen und je Paket einen Verlaufspunkt merken."""
        jetzt = self.uhr()
        geordnet = sorted(((daten.paketzeit(s, lief) or jetzt, i, s) for i, (s, lief, _) in enumerate(pakete)))
        punkte = {p["t"]: p for p in self.verlauf}
        # Eigener Stand für den Verlauf, damit auch nachträglich importierte Pakete zählen.
        ab = min(geordnet[0][0], jetzt + 300) if geordnet else 0
        lauf = {k: w for k, w in self.stand["werte"].items() if w[2] <= ab}
        for zeit, _, satz in geordnet:
            zeit = min(zeit, jetzt + 300)
            daten.einfuegen(self.stand["werte"], satz, zeit)
            a = daten.ansicht(daten.einfuegen(lauf, satz, zeit))
            if a["soc"] is not None:
                punkte[round(zeit)] = {"t": round(zeit), "soc": a["soc"], "km": a["reichweite_km"],
                                       "kw": a["laden"]["leistung_kw"], "l": a["laden"]["laeuft"],
                                       "odo": a["km_stand"]}
        grenze = jetzt - VERLAUF_TAGE * 86400
        self.verlauf = [punkte[t] for t in sorted(punkte) if t >= grenze]
        if pakete:
            self.speicher.schreiben("verlauf.json", {"vin": self.stand["vin"], "punkte": self.verlauf})

    # ---------------------------------------------------------------- Import
    def importieren(self, roh, name):
        """Eine ZIP- oder JSON-Datei aus dem Portal übernehmen. Gibt eine Meldung zurück."""
        if len(roh) > MAX_DATEI:
            raise EingabeFehler("Die Datei ist zu groß (höchstens 20 MB).")
        try:
            saetze = entpacken(roh, name)
        except PortalFehler as fehler:
            raise EingabeFehler(str(fehler)) from fehler
        with self.sperre:
            vins = {str(s.get("vin") or "") for s in saetze}
            if len(vins) > 1:
                raise EingabeFehler("Die Datei enthält Daten mehrerer Fahrzeuge.")
            vin = vins.pop()
            soll = self.speicher.konfig["vin"] or self.stand["vin"]
            if vin and soll and vin != soll:
                raise EingabeFehler("Die Datei gehört zu einem anderen Fahrzeug (VIN passt nicht).")
            if vin and not self.stand["vin"]:
                self.stand["vin"] = vin
            vorher = len(self.stand["werte"])
            self._einpflegen([(s, None, name) for s in saetze])
            self.stand["hinweis"] = None
            self._sichern()
            neu = len(self.stand["werte"]) - vorher
        return f"{name}: {len(saetze)} Paket(e) übernommen, {neu} neue Felder."

    def ordner_pruefen(self):
        """Dateien aus daten/import übernehmen und nach erledigt bzw. fehler verschieben."""
        for datei in sorted(self.import_ordner.iterdir()):
            if not datei.is_file() or datei.suffix.lower() not in (".zip", ".json"):
                continue
            try:
                st = datei.stat()
                if self.uhr() - st.st_mtime < 3:       # wird vielleicht noch kopiert
                    continue
                if st.st_size > MAX_DATEI:
                    raise EingabeFehler("Die Datei ist zu groß (höchstens 20 MB).")
                self.import_meldung = self.importieren(datei.read_bytes(), datei.name)
                ziel = "erledigt"
            except (EingabeFehler, OSError) as fehler:
                self.import_meldung, ziel = f"{datei.name}: {fehler}", "fehler"
            try:
                (self.import_ordner / ziel).mkdir(exist_ok=True)
                datei.replace(self.import_ordner / ziel / datei.name)
            except OSError:
                pass

    # ---------------------------------------------------------------- Faden
    def _schleife(self):
        while not self.ende:
            try:
                self.ordner_pruefen()
            except OSError:
                pass
            faellig = self.naechste()
            if faellig is not None and faellig <= self.uhr():
                self.einmal()
                continue
            self.wecker.wait(10 if faellig is None else max(0.2, min(faellig - self.uhr(), 10)))
            self.wecker.clear()

    def start(self):
        self.faden = threading.Thread(target=self._schleife, daemon=True)
        self.faden.start()

    def stopp(self):
        self.ende = True
        self.wecker.set()
        if self.faden:
            self.faden.join(timeout=3)


def ladevorgaenge(punkte):
    """Zusammenhängende Ladepunkte zu Ladevorgängen bündeln (neueste zuerst)."""
    fertig, offen = [], None
    for p in punkte:
        if offen and p["t"] - offen["ende"] > 3 * 3600:
            fertig.append(offen)
            offen = None
        if p["l"]:
            if offen is None:
                offen = {"start": p["t"], "ende": p["t"], "von": p["soc"], "bis": p["soc"], "max_kw": p["kw"]}
            offen.update(ende=p["t"], bis=p["soc"], max_kw=max(offen["max_kw"] or 0, p["kw"] or 0))
        elif offen:
            offen.update(ende=p["t"], bis=max(offen["bis"], p["soc"]))
            fertig.append(offen)
            offen = None
    if offen:
        fertig.append(offen)
    return fertig[::-1]

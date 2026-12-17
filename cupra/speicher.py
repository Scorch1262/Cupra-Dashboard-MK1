"""Einstellungen und Daten als JSON-Dateien im Ordner daten."""

import base64
import json
import os
import re
import threading
from pathlib import Path

VIN_MUSTER = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
INTERVALLE = (5, 10, 15, 30, 60)      # Minuten; das Portal liefert etwa alle 15 Minuten
VERLAUF_TAGE = 90


class EingabeFehler(Exception):
    pass


def _dpapi(daten, verschluesseln):
    """Windows-Datenschutz: nur derselbe Windows-Benutzer kann entschlüsseln."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]

    puffer = ctypes.create_string_buffer(daten, len(daten))
    ein, aus = Blob(len(daten), ctypes.cast(puffer, ctypes.POINTER(ctypes.c_char))), Blob()
    funktion = ctypes.windll.crypt32.CryptProtectData if verschluesseln else ctypes.windll.crypt32.CryptUnprotectData
    if not funktion(ctypes.byref(ein), None, None, None, None, 1, ctypes.byref(aus)):
        raise OSError("Windows-Datenschutz fehlgeschlagen")
    try:
        return ctypes.string_at(aus.p, aus.n)
    finally:
        ctypes.windll.kernel32.LocalFree(aus.p)


def verbergen(text):
    if not text or os.name != "nt":
        return text
    return "dpapi:" + base64.b64encode(_dpapi(text.encode(), True)).decode()


def aufdecken(text):
    if not isinstance(text, str) or not text.startswith("dpapi:"):
        return text
    try:
        return _dpapi(base64.b64decode(text[6:]), False).decode()
    except (OSError, ValueError, AttributeError):
        return ""          # auf anderem PC kopiert: Passwort neu eingeben


class Speicher:
    def __init__(self, ordner):
        self.ordner = Path(ordner)
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.sperre = threading.RLock()
        self.konfig = {"email": "", "passwort": "", "vin": "", "intervall": 15}
        geladen = self.lesen("konfig.json", {})
        if isinstance(geladen, dict):
            self.konfig.update({k: v for k, v in geladen.items() if k in self.konfig})
        self.konfig["passwort"] = aufdecken(self.konfig["passwort"])
        if self.konfig["intervall"] not in INTERVALLE:
            self.konfig["intervall"] = 15

    def lesen(self, name, ersatz):
        try:
            return json.loads((self.ordner / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ersatz

    def schreiben(self, name, inhalt):
        with self.sperre:
            ziel = self.ordner / name
            neu = ziel.with_suffix(".tmp")
            neu.write_text(json.dumps(inhalt, ensure_ascii=False), encoding="utf-8")
            if os.name != "nt":
                os.chmod(neu, 0o600)
            os.replace(neu, ziel)

    def aendern(self, email, passwort, vin, intervall):
        """Prüft und speichert. Rückgabe: True, wenn Zugang oder Fahrzeug anders sind."""
        email = str(email or "").strip()
        passwort = str(passwort or "")
        vin = str(vin or "").strip().upper()
        if email and not re.fullmatch(r"[^@\s]{1,100}@[^@\s]{1,100}", email):
            raise EingabeFehler("Die E-Mail-Adresse ist ungültig.")
        if len(passwort) > 200:
            raise EingabeFehler("Das Passwort ist zu lang.")
        if vin and not VIN_MUSTER.fullmatch(vin):
            raise EingabeFehler("Die VIN hat 17 Zeichen (ohne I, O, Q) oder bleibt leer.")
        if intervall not in INTERVALLE:
            raise EingabeFehler("Dieses Intervall gibt es nicht.")
        with self.sperre:
            alt = dict(self.konfig)
            if email and not passwort:
                if email != alt["email"] or not alt["passwort"]:
                    raise EingabeFehler("Bitte das Passwort eingeben.")
                passwort = alt["passwort"]
            self.konfig = {"email": email, "passwort": passwort if email else "", "vin": vin,
                           "intervall": intervall}
            self.schreiben("konfig.json", dict(self.konfig, passwort=verbergen(self.konfig["passwort"])))
        return (email, self.konfig["passwort"], vin) != (alt["email"], alt["passwort"], alt["vin"])

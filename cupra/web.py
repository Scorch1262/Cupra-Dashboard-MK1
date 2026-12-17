"""Webserver und JSON-Schnittstelle (nur Standardbibliothek)."""

import ipaddress
import json
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import APP_NAME, APP_VERSION
from .abfrage import MAX_DATEI, ladevorgaenge
from .daten import alle_werte, ansicht
from .speicher import INTERVALLE, EingabeFehler

DATEIEN = {
    "index.html": "text/html; charset=utf-8", "style.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8", "manifest.json": "application/manifest+json",
    "icon.png": "image/png", "icon-192.png": "image/png", "icon-512.png": "image/png",
    "apple-touch-icon.png": "image/png",
}
# Eigener Kopf: fremde Webseiten im Browser können damit keine Einstellungen ändern.
KOPF = "X-Cupra-Dashboard"


def daten(abfrage, demo):
    with abfrage.sperre:
        s = abfrage.stand
        fahrzeug = None
        if s["werte"]:
            fahrzeug = ansicht(s["werte"])
            fahrzeug.update(name=s["name"] or "Cupra Raval", vin_ende=s["vin"][-6:])
        return {
            "app": APP_NAME, "version": APP_VERSION, "demo": demo, "jetzt": abfrage.uhr(),
            "eingerichtet": demo or abfrage.eingerichtet(), "fahrzeug": fahrzeug,
            "abruf": s["abruf"], "naechste": abfrage.naechste(), "laeuft": abfrage.laeuft,
            "fehler": s["fehler"], "hinweis": s["hinweis"], "import": abfrage.import_meldung,
        }


def handler_bauen(web_ordner, abfrage, demo, mqtt):
    web_ordner = Path(web_ordner)
    rechnername = socket.gethostname().lower()

    class Handler(BaseHTTPRequestHandler):
        server_version = "CupraDashboard"
        sys_version = ""
        timeout = 20

        def log_message(self, *args):
            pass

        def antwort(self, inhalt, typ="application/json; charset=utf-8", code=200):
            if not isinstance(inhalt, bytes):
                inhalt = json.dumps(inhalt, ensure_ascii=False).encode()
            self.send_response(code)
            for name, wert in (
                    ("Content-Type", typ), ("Content-Length", str(len(inhalt))),
                    ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                    ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
                    ("Content-Security-Policy", "default-src 'self'; img-src 'self' data: https:")):
                self.send_header(name, wert)
            self.end_headers()
            self.wfile.write(inhalt)

        def fehler(self, text, code=400):
            self.antwort({"fehler": text}, code=code)

        def host_erlaubt(self):
            """Schutz vor DNS-Rebinding: nur IP-Adressen und Namen aus dem Heimnetz."""
            name = urlsplit("//" + self.headers.get("Host", "")).hostname or ""
            try:
                ipaddress.ip_address(name)
                return True
            except ValueError:
                return bool(name) and ("." not in name or name == rechnername
                                       or name.endswith((".local", ".lan", ".home.arpa", ".fritz.box")))

        def do_GET(self):
            if not self.host_erlaubt():
                return self.fehler("Adresse nicht erlaubt. Bitte die IP-Adresse verwenden.", 403)
            teile = urlsplit(self.path)
            pfad = teile.path
            name = "index.html" if pfad == "/" else pfad.lstrip("/")
            if name == "apple-touch-icon-precomposed.png":
                name = "apple-touch-icon.png"
            if name in DATEIEN:
                return self.antwort((web_ordner / name).read_bytes(), DATEIEN[name])
            if pfad == "/api/data":
                return self.antwort(daten(abfrage, demo))
            if pfad == "/api/verlauf":
                try:
                    tage = min(90, max(1, int(parse_qs(teile.query).get("tage", ["7"])[0])))
                except ValueError:
                    return self.fehler("Ungültige Anfrage.")
                with abfrage.sperre:
                    punkte = list(abfrage.verlauf)
                ab = abfrage.uhr() - tage * 86400
                return self.antwort({"punkte": [p for p in punkte if p["t"] >= ab],
                                     "ladungen": ladevorgaenge(punkte)[:30]})
            if pfad == "/api/werte":
                with abfrage.sperre:
                    return self.antwort({"werte": alle_werte(abfrage.stand["werte"])})
            if pfad == "/api/konfig":
                k = abfrage.speicher.konfig      # das Passwort wird nie ausgeliefert
                return self.antwort({"email": k["email"], "passwort_da": bool(k["passwort"]), "vin": k["vin"],
                                     "intervall": k["intervall"], "intervalle": INTERVALLE,
                                     "ordner": str(abfrage.import_ordner)})
            if pfad == "/api/mqtt":
                return self.antwort(mqtt.oeffentlich())
            return self.fehler("Nicht gefunden.", 404)

        def do_POST(self):
            if not self.host_erlaubt() or self.headers.get(KOPF) != "1":
                return self.fehler("Anfrage abgelehnt.", 403)
            if demo:
                return self.fehler("Im Demo-Modus sind die Einstellungen gesperrt.")
            if self.path == "/api/import":
                return self.importieren()
            try:
                laenge = int(self.headers.get("Content-Length") or 0)
                if not 0 <= laenge <= 4096:
                    return self.fehler("Anfrage zu groß.", 413)
                d = json.loads(self.rfile.read(laenge) or b"{}")
                assert isinstance(d, dict)
            except (ValueError, AssertionError):
                return self.fehler("Ungültige Anfrage.")
            if self.path == "/api/aktualisieren":
                return self.antwort({"meldung": abfrage.anfordern()})
            if self.path in ("/api/mqtt", "/api/mqtt/auswahl"):
                try:
                    if self.path == "/api/mqtt":
                        mqtt.aendern(d)
                    else:
                        mqtt.auswaehlen(d.get("themen"), d.get("senden"))
                except EingabeFehler as exc:
                    return self.fehler(str(exc))
                return self.antwort({"ok": True})
            if self.path == "/api/konfig":
                try:
                    andere = abfrage.speicher.aendern(d.get("email"), d.get("passwort"), d.get("vin"),
                                                      d.get("intervall"))
                except EingabeFehler as exc:
                    return self.fehler(str(exc))
                abfrage.neu_einrichten(andere)
                return self.antwort({"ok": True})
            return self.fehler("Nicht gefunden.", 404)

        def importieren(self):
            try:
                laenge = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                return self.fehler("Ungültige Anfrage.")
            if not 0 < laenge <= MAX_DATEI:
                return self.fehler("Die Datei ist leer oder größer als 20 MB.", 413)
            name = unquote(self.headers.get("X-Dateiname", "Datei"))[:100]
            try:
                return self.antwort({"meldung": abfrage.importieren(self.rfile.read(laenge), name)})
            except EingabeFehler as exc:
                return self.fehler(str(exc))

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # Unter Windows darf ein zweiter Start den Port nicht übernehmen.
    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

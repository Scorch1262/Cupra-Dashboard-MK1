"""Cupra-Dashboard-MK1 – Programmstart."""

import argparse
import contextlib
import json
import socket
import ssl
import sys
import tempfile
import threading
import urllib.request
import webbrowser
from pathlib import Path

from cupra import APP_NAME, APP_VERSION, demo
from cupra.abfrage import Abfrage
from cupra.mqtt import Mqtt
from cupra.speicher import Speicher, aufdecken, verbergen
from cupra.web import DATEIEN, Server, handler_bauen

PORT = 8112


def ressource(name):
    """Mitgelieferte Dateien (auch in der onefile-exe)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / name


def programmordner():
    basis = sys.executable if getattr(sys, "frozen", False) else __file__
    return Path(basis).resolve().parent


def lan_ip():
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))  # sendet nichts, ermittelt nur die eigene Adresse
        return s.getsockname()[0]
    return "127.0.0.1"


def demo_abfrage(ordner):
    abfrage = Abfrage(Speicher(ordner))
    abfrage.stand.update(vin=demo.DEMO_VIN, name="Raval (Demo)")
    abfrage._einpflegen(demo.pakete())
    abfrage.stand["abruf"] = abfrage.uhr()
    return abfrage


def selbsttest():
    """Prüft die fertige exe: HTTPS-Unterstützung, Weboberfläche, Datenweg."""
    ssl.create_default_context()
    assert aufdecken(verbergen("Prüf-Text")) == "Prüf-Text"   # Windows-Datenschutz
    with tempfile.TemporaryDirectory() as ordner:
        abfrage = demo_abfrage(ordner)
        server = Server(("127.0.0.1", 0), handler_bauen(ressource("web"), abfrage, True,
                                                        Mqtt(abfrage.speicher, abfrage)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        basis = f"http://127.0.0.1:{server.server_address[1]}"
        # Ohne Systemproxy, sonst scheitert der Test auf manchen Firmenrechnern.
        oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            for pfad in ["/", "/api/werte", "/api/verlauf", "/api/konfig", "/api/werte", "/api/mqtt", *(f"/{n}" for n in DATEIEN)]:
                with oeffner.open(basis + pfad, timeout=10) as r:
                    assert r.status == 200, pfad
            with oeffner.open(basis + "/api/data", timeout=10) as r:
                d = json.load(r)
            assert d["fahrzeug"]["soc"] == 62, d
            assert d["fahrzeug"]["reichweite_km"] == 248, d
        finally:
            server.shutdown()
            server.server_close()
    print(f"Selbsttest bestanden: {APP_NAME} v{APP_VERSION}")
    return 0


def main():
    p = argparse.ArgumentParser(description=f"{APP_NAME} v{APP_VERSION}")
    p.add_argument("--port", type=int, default=PORT, help=f"Webport (Standard {PORT})")
    p.add_argument("--host", default="0.0.0.0", help="127.0.0.1 = nur auf diesem PC")
    p.add_argument("--daten", help="Ordner für Einstellungen (Standard: daten neben dem Programm)")
    p.add_argument("--demo", action="store_true", help="mit erfundenen Daten starten")
    p.add_argument("--kein-browser", action="store_true")
    p.add_argument("--selbsttest", action="store_true")
    args = p.parse_args()
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(errors="replace")
    if args.selbsttest:
        return selbsttest()

    with contextlib.ExitStack() as aufraeumen:
        if args.demo:
            ordner = Path(aufraeumen.enter_context(tempfile.TemporaryDirectory()))
            abfrage = demo_abfrage(ordner)
        else:
            ordner = Path(args.daten) if args.daten else programmordner() / "daten"
            abfrage = Abfrage(Speicher(ordner))
        mqtt = Mqtt(abfrage.speicher, abfrage)
        try:
            server = Server((args.host, args.port), handler_bauen(ressource("web"), abfrage, args.demo, mqtt))
        except OSError:
            print(f"\n[FEHLER] Port {args.port} ist belegt. Läuft das Dashboard schon?\n"
                  f"         Anderen Port wählen mit:  --port {args.port + 1}\n")
            if getattr(sys, "frozen", False):
                with contextlib.suppress(EOFError, KeyboardInterrupt):
                    input("Eingabetaste zum Schließen …")
            return 1
        abfrage.start()
        if not args.demo:
            mqtt.start()
        adresse = f"http://127.0.0.1:{args.port}"
        print(f"\n  {APP_NAME} v{APP_VERSION}{'  (DEMO)' if args.demo else ''}\n"
              f"  Auf diesem PC:  {adresse}")
        if args.host == "0.0.0.0":
            print(f"  Im Netzwerk:    http://{lan_ip()}:{args.port}")
        print(f"  Daten:          {ordner}\n  Beenden mit Strg+C\n")
        if not args.kein_browser:
            threading.Timer(0.8, webbrowser.open, (adresse,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            mqtt.stopp()
            abfrage.stopp()
            server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

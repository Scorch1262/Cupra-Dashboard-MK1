import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from functools import partial
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(WURZEL))
sys.path.insert(0, str(WURZEL / "tests"))

from cupra import daten, demo                                  # noqa: E402
from cupra.abfrage import Abfrage, ladevorgaenge               # noqa: E402
from cupra.mqtt import Mqtt                                    # noqa: E402
from cupra.portal import Portal, PortalFehler, entpacken       # noqa: E402
from cupra.speicher import EingabeFehler, Speicher             # noqa: E402
from cupra.web import Server, handler_bauen                    # noqa: E402
from fake_broker import FakeBroker                             # noqa: E402
from falsches_portal import FalschesPortal, als_zip            # noqa: E402

VIN = demo.DEMO_VIN
MAIL = "test@example.com"
RAVAL = json.loads((WURZEL / "tests" / "raval_sample_dataset.json").read_text(encoding="utf-8"))


def ansicht_von(*saetze):
    werte = {}
    for i, s in enumerate(saetze):
        daten.einfuegen(werte, s, daten.paketzeit(s, i + 1))
    return daten.ansicht(werte)


def satz(vin=VIN, **felder):
    return {"vin": vin, "Data": [{"key": k, "dataFieldName": k.replace("__", "."), "value": str(w)}
                                 for k, w in felder.items()]}


class DatenTest(unittest.TestCase):
    def test_raval_beispiel(self):
        a = ansicht_von(RAVAL)
        self.assertEqual((a["soc"], a["reichweite_km"], a["km_stand"]), (89, 357, 116))
        self.assertEqual(a["laden"]["zustand"], "Nicht ladebereit")
        self.assertEqual((a["laden"]["ziel"], a["laden"]["schonziel"]), (100, 80))
        self.assertTrue(a["schloss"]["verriegelt"])
        self.assertEqual((a["klima"]["zustand"], a["klima"]["innen"], a["klima"]["aussen"]), ("Aus", 16, 12.0))

    def test_neuer_wert_gewinnt_und_alter_import_nicht(self):
        werte = {}
        daten.einfuegen(werte, satz(state_of_charge=50), 200)
        daten.einfuegen(werte, satz(state_of_charge=80), 100)
        self.assertEqual(daten.ansicht(werte)["soc"], 50)

    def test_platzhalter_und_leeres(self):
        a = ansicht_von(satz(mileage__value=4294967295, state_of_charge="", locked="x"))
        self.assertEqual((a["km_stand"], a["soc"], a["schloss"]["verriegelt"]), (None, None, None))
        self.assertIsNone(daten.ansicht({})["stand_fahrzeug"])

    def test_listenformat_tueren(self):
        a = ansicht_von(demo.paket())
        self.assertEqual((a["schloss"]["tueren_zu"], a["schloss"]["fenster_zu"]), (True, True))
        p = demo.paket()
        for e in p["Data"]:
            if e["dataFieldName"] == "doors.[2].open":
                e["value"] = "true"
        self.assertFalse(ansicht_von(p)["schloss"]["tueren_zu"])

    def test_entpacken(self):
        self.assertEqual(entpacken(als_zip(RAVAL), "a.zip")[0]["vin"], RAVAL["vin"])
        for kaputt in (b"kein json", b"[1,2]", b'{"a":1}'):
            with self.assertRaises(PortalFehler):
                entpacken(kaputt, "x.json")


class PortalTest(unittest.TestCase):
    def setUp(self):
        self.p = FalschesPortal(VIN, {"a.zip": ("2026-12-01T10:00:00Z", demo.paket(50, t=1796119200)),
                                      "b.zip": ("2026-12-01T10:15:00Z", demo.paket(55, t=1796120100))})

    def tearDown(self):
        self.p.stop()

    def client(self, passwort="richtig"):
        return Portal(MAIL, passwort, self.p.portal, self.p.identity, timeout=5)

    def test_anmeldearten_und_abruf(self):
        for art in ("auth0", "signin", "werbung"):
            self.p.art = art
            c = self.client()
            self.assertEqual(c.fahrzeuge(), [VIN], art)
            self.assertEqual(c.datenauftrag(VIN), "id-1")
            self.assertEqual(len(c.liste(VIN, "id-1")), 2)
            self.assertEqual(c.laden(VIN, "id-1", "a.zip")[0]["vin"], VIN)
        self.p.abgelaufen = True                       # Sitzung abgelaufen -> neu anmelden
        self.assertEqual(c.fahrzeuge(), [VIN])

    def test_fehler(self):
        for art, passwort, erwartet in (("auth0", "falsch", "zugang"), ("signin", "falsch", "zugang"),
                                        ("agb", "richtig", "zustimmung"), ("unbekannt", "richtig", "ablauf")):
            self.p.art, self.p.passwort_posts = art, 0
            with self.assertRaises(PortalFehler) as e:
                self.client(passwort).fahrzeuge()
            self.assertEqual(e.exception.art, erwartet, art)
            self.assertLessEqual(self.p.passwort_posts, 1, art)

    def test_passwort_nie_an_fremde_adresse(self):
        c = self.client()
        self.assertFalse(c._host_erlaubt("https://boese.example.com/x"))

    def abfrage(self, ordner, passwort="richtig"):
        s = Speicher(ordner)
        s.aendern(MAIL, passwort, "", 15)
        klasse = partial(Portal, portal=self.p.portal, identity=self.p.identity, timeout=5)
        return Abfrage(s, portal=klasse, uhr=lambda: 1796130000.0)

    def test_ablauf_und_neustart(self):
        with tempfile.TemporaryDirectory() as d:
            a = self.abfrage(d)
            a.einmal()
            self.assertIsNone(a.stand["fehler"])
            self.assertEqual((a.stand["vin"], a.stand["name"]), (VIN, "Testwagen"))
            self.assertEqual([p["soc"] for p in a.verlauf], [50, 55])
            self.assertEqual(a.naechste(), 1796130000.0 + 900)
            b = self.abfrage(d)
            self.assertEqual(daten.ansicht(b.stand["werte"])["soc"], 55)
            self.assertEqual(len(b.verlauf), 2)

    def test_falsches_passwort_stoppt_abrufe(self):
        with tempfile.TemporaryDirectory() as d:
            a = self.abfrage(d, "falsch")
            a.einmal()
            self.assertIsNone(a.naechste())
            a.anfordern()
            self.assertIsNone(a.naechste())
            self.assertIsNone(self.abfrage(d, "falsch").stand["werte"].get("x"))
            a.neu_einrichten(a.speicher.aendern(MAIL, "richtig", "", 15))
            self.assertIsNotNone(a.naechste())

    def test_abbruch_beim_laden_behaelt_geladenes(self):
        with tempfile.TemporaryDirectory() as d:
            a = self.abfrage(d)
            echt = a.portal_klasse

            def gebremst(*args):
                c = echt(*args)
                laden = c.laden

                def einmal(vin, kennung, name):
                    if name == "b.zip":
                        raise PortalFehler("limit", "voll", 900)
                    return laden(vin, kennung, name)
                c.laden = einmal
                return c

            a.portal_klasse = gebremst
            a.einmal()
            self.assertEqual((a.stand["fehlerart"], a.stand["gesehen"]), ("limit", ["a.zip"]))
            self.assertEqual([p["soc"] for p in a.verlauf], [50])
            a.portal_klasse, a.portal = echt, None
            a.einmal()
            self.assertEqual([p["soc"] for p in a.verlauf], [50, 55])

    def test_ohne_datenanforderung(self):
        self.p.auftrag = False
        with tempfile.TemporaryDirectory() as d:
            a = self.abfrage(d)
            a.einmal()
            self.assertIn("Datenanforderung", a.stand["fehler"])


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        self.a = Abfrage(Speicher(self.ordner.name))

    def tearDown(self):
        self.ordner.cleanup()

    def test_ordner(self):
        gut, schlecht = self.a.import_ordner / "a.zip", self.a.import_ordner / "b.json"
        gut.write_bytes(als_zip(demo.paket(44)))
        schlecht.write_text("kaputt")
        for f in (gut, schlecht):
            os.utime(f, (time.time() - 60,) * 2)
        self.a.ordner_pruefen()
        self.assertEqual(daten.ansicht(self.a.stand["werte"])["soc"], 44)
        self.assertTrue((self.a.import_ordner / "erledigt" / "a.zip").is_file())
        self.assertTrue((self.a.import_ordner / "fehler" / "b.json").is_file())

    def test_aelterer_import_ergaenzt_verlauf(self):
        jetzt = time.time()
        self.a.importieren(als_zip(demo.paket(60, False, jetzt - 100)), "neu.zip")
        self.a.importieren(als_zip(demo.paket(40, True, jetzt - 9000)), "alt.zip")
        self.assertEqual([p["soc"] for p in self.a.verlauf], [40, 60])
        a = daten.ansicht(self.a.stand["werte"])
        self.assertEqual((a["soc"], a["laden"]["leistung_kw"]), (60, 0))

    def test_fremdes_fahrzeug_abgelehnt(self):
        self.a.importieren(als_zip(demo.paket(44)), "a.zip")
        with self.assertRaises(EingabeFehler):
            self.a.importieren(als_zip(demo.paket(44, vin="VSSDEM00000000002")), "b.zip")

    def test_eingaben(self):
        s = self.a.speicher
        for args in (("keine-mail", "x", "", 15), (MAIL, "", "", 15), (MAIL, "x", "kurz", 15), (MAIL, "x", "", 1)):
            with self.assertRaises(EingabeFehler):
                s.aendern(*args)
        s.aendern(MAIL, "geheim-123", "", 15)
        with self.assertRaises(EingabeFehler):
            s.aendern("andere@example.com", "", "", 15)
        self.assertEqual(Speicher(self.ordner.name).konfig["passwort"], "geheim-123")

    def test_ladevorgang(self):
        p = [{"t": i * 600, "soc": s, "kw": 11, "l": ladt} for i, (s, ladt) in enumerate(
            [(40, False), (41, True), (50, True), (55, False)])]
        self.assertEqual([(x["von"], x["bis"]) for x in ladevorgaenge(p)], [(41, 55)])


class WebTest(unittest.TestCase):
    def setUp(self):
        self.ordner = tempfile.TemporaryDirectory()
        s = Speicher(self.ordner.name)
        s.aendern(MAIL, "streng-geheim-42", "", 15)
        self.abfrage = Abfrage(s)
        self.server = Server(("127.0.0.1", 0), handler_bauen(WURZEL / "web", self.abfrage, False,
                                                             Mqtt(s, self.abfrage)))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.basis = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.ordner.cleanup()

    def status(self, pfad, kopf=None, koerper=None):
        try:
            with self.oeffner.open(urllib.request.Request(self.basis + pfad, koerper, kopf or {}), timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_passwort_bleibt_geheim(self):
        for pfad in ("/api/konfig", "/api/data", "/api/werte", "/api/verlauf", "/api/mqtt"):
            code, inhalt = self.status(pfad)
            self.assertEqual(code, 200)
            self.assertNotIn(b"streng-geheim-42", inhalt)

    def test_schutz_und_upload(self):
        roh = als_zip(demo.paket(33))
        self.assertEqual(self.status("/api/import", koerper=roh)[0], 403)
        kopf = {"X-Cupra-Dashboard": "1", "X-Dateiname": "a.zip"}
        self.assertEqual(self.status("/api/import", kopf, roh)[0], 200)
        self.assertEqual(json.loads(self.status("/api/data")[1])["fahrzeug"]["soc"], 33)
        self.assertEqual(self.status("/api/import", kopf, b"quatsch")[0], 400)
        self.assertEqual(self.status("/api/data", {"Host": "boese.example.com"})[0], 403)
        self.assertEqual(self.status("/..%2Fapp.py")[0], 404)

    def test_ipad_symbol(self):
        self.assertIn(b'rel="apple-touch-icon"', self.status("/")[1])
        for name in ("apple-touch-icon.png", "apple-touch-icon-precomposed.png"):
            code, bild = self.status("/" + name)
            self.assertEqual((code, bild[1:4]), (200, b"PNG"))


def warte(bedingung, sekunden=8):
    ende = time.time() + sekunden
    while time.time() < ende:
        if bedingung():
            return True
        time.sleep(0.05)
    return False


class MqttTest(unittest.TestCase):
    def test_senden_und_ende(self):
        with tempfile.TemporaryDirectory() as d:
            a = Abfrage(Speicher(d))
            a.importieren(als_zip(demo.paket(62)), "a.zip")
            broker = FakeBroker("nutzer", "geheim")
            m = Mqtt(a.speicher, a)
            m.aendern({"aktiv": True, "host": "127.0.0.1", "port": broker.port, "benutzer": "nutzer",
                       "passwort": "geheim", "basis": "cupra", "retain": True})
            m.start()
            n = broker.nachrichten
            try:
                self.assertTrue(warte(lambda: n.get("cupra/schloss/verriegelt") == "1"))
                self.assertEqual(n["cupra/akku/ladestand"], "62")
                self.assertEqual(n["cupra/status"], "online")
                m.auswaehlen(["akku/ladestand"], False)
                self.assertTrue(warte(lambda: n["cupra/akku/ladestand"] == ""))
            finally:
                m.stopp()
                broker.stop()
            self.assertTrue(warte(lambda: n["cupra/status"] == "offline"))


if __name__ == "__main__":
    unittest.main()

# Übergabe (Stand v1.0.0)

- `app.py` Start, Demo, Selbsttest · Version in `cupra/__init__.py`
- `cupra/portal.py` Anmeldung und Download · `cupra/abfrage.py` Zeitplan, Import, Verlauf
- `cupra/daten.py` Zusammenführen und Aufbereiten · `cupra/web.py` Webserver · `cupra/mqtt.py`

## Offen / ungetestet
- Nie mit einem echten Konto, Fahrzeug oder dem echten Portal getestet (nur `tests/falsches_portal.py`).
- VW hat für EU Data Act 2.0.0 (14.12.2026) eine neue Anmeldung angekündigt; ob der Ablauf damit geht,
  ist offen. Ersatzweg: Datei-Import.
- Das Listenformat (`doors.[n]` …) seit 15.12.2026 wurde nur an einem ID.3 beschrieben, nicht am Raval.
- Windows-Build und `.bat`-Dateien nicht unter Windows ausgeführt.
- Später: offizielle „Vehicle Data API“ des VW Group Datahub (Beta ab 2027 angekündigt, Raval genannt).

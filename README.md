# Cupra-Dashboard-MK1

Version **1.0.1** – zeigt die Daten eines Cupra (z. B. Raval) auf einer Webseite im eigenen Netzwerk.
Privates Projekt, kein Produkt von Cupra oder Volkswagen.

## Woher die Daten kommen

Das Auto lässt sich nach heutigem Stand **nicht direkt per WLAN** auslesen, und die Schnittstelle der
MyCupra-App ist seit Juni 2026 für Fremdprogramme gesperrt. Das Programm nutzt deshalb das
[EU-Data-Act-Portal](https://eu-data-act.vwgroup-datahub.com/) des VW-Konzerns:

```
Auto ──Mobilfunk──▶ VW-Portal ◀──Internet (HTTPS)── Dashboard ◀──Heimnetz── Handy / iPad / PC
```

- Neue Daten etwa alle **15 Minuten**, keine Live-Anzeige.
- **Nur lesend**: kein Verriegeln, Vorklimatisieren oder Ladestart.
- Keine Parkposition.
- Welche Werte kommen, hängt vom Auto ab. Ein geparktes Auto meldet oft nur wenig.
- Die Anmeldung am Portal ist keine dokumentierte Schnittstelle. Ändert VW die Anmeldeseiten, funktioniert
  der automatische Abruf nicht mehr – dann hilft der Datei-Import.

## Einrichtung

1. Am Portal mit dem Cupra-Konto anmelden und das Auto verbinden (*Data clusters → Vehicle overview*).
2. Beim Fahrzeug **Get customised data**: fortlaufende Lieferung, alle 15 Minuten, alle Datengruppen.
3. exe aus dem Release bzw. den GitHub-Actions-Artefakten entpacken und starten.
4. Windows-Firewall: Zugriff im **privaten** Netzwerk erlauben.
5. Unter **Einstellungen** E-Mail und Passwort eintragen (am besten direkt am Dashboard-Rechner).
6. Andere Geräte: `http://<IP-des-PCs>:8112` (die Adresse steht im Programmfenster).

Verlangt VW eine Zustimmung, einmal im Browser am Portal anmelden. Das Programm stimmt nie selbst zu.
Bei abgelehntem Passwort stoppt der Abruf, damit das Konto nicht gesperrt wird.

## Datei-Import (ohne automatische Anmeldung)

ZIP-Dateien aus dem Portal herunterladen und unter *Einstellungen* hochladen oder in `daten/import`
legen. Verarbeitete Dateien wandern nach `erledigt`, unlesbare nach `fehler`.

## iPad-Web-App

Seite in Safari öffnen, dann *Teilen → Zum Home-Bildschirm*. Das eigene Symbol wird übernommen.

![Symbol](web/icon-192.png)

## MQTT

Reiter **MQTT**: Broker eintragen, Haken bei *Werte an den Broker senden*, speichern. Jeder Wert hat ein
eigenes Thema, z. B. `cupra/akku/ladestand` oder `cupra/laden/leistung_kw`; Ja/Nein wird als `1`/`0` gesendet.

- Pro Wert wählbar, Basis-Thema frei wählbar oder leer.
- `<basis>/status` meldet `online` / `offline` (per Last Will auch beim Absturz).
- `<basis>/abfrage/ok` ist `0`, wenn der letzte Abruf fehlschlug.
- Nur Senden, ohne TLS. Das MQTT-Passwort steht unverschlüsselt in `daten/mqtt.json`.

## Startoptionen

| Option | Wirkung |
|---|---|
| `--demo` | erfundene Daten, ohne Auto und Internet |
| `--port 8113` | anderer Port (Standard 8112) |
| `--host 127.0.0.1` | nur auf diesem PC erreichbar |
| `--daten <Ordner>` | anderer Speicherort |
| `--kein-browser` | Browser nicht öffnen |

Mit Python 3.11 oder neuer läuft es auch ohne exe (`python app.py`), ohne Zusatzpakete.

## Sicherheit

- Das Kontopasswort liegt in `daten/konfig.json`, unter Windows mit dem Windows-Datenschutz (DPAPI)
  verschlüsselt, auf anderen Systemen im Klartext. Den Ordner nie ins Repo legen.
- Die Weboberfläche hat **kein Passwort**. Wer im Heimnetz ist, sieht die Daten und kann Einstellungen
  ändern. Keine Portfreigabe ins Internet einrichten.

## Bauen

- **GitHub Actions:** Push auf `main` baut die exe; ein Tag `v1.0.1` legt ein Release an.
- **Ohne Internet:** siehe [offline_build_kit/ANLEITUNG.md](offline_build_kit/ANLEITUNG.md).

## Bilder (Demo-Daten)

![Übersicht](docs/screenshot-uebersicht.png)
![Verlauf](docs/screenshot-verlauf.png)
![Einstellungen](docs/screenshot-einstellungen.png)
![MQTT](docs/screenshot-mqtt.png)
![Handy](docs/screenshot-handy.png)

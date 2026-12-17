# Offline-Build-Kit v1.0.1 – Cupra-Dashboard-MK1

Baut die Windows-exe auf einem PC ohne Internet. Der Mac lädt die Pakete, Windows installiert und baut.

| Datei | Zweck |
|---|---|
| `1_mac_pakete_herunterladen.sh` | Schritt 1, Mac mit Internet |
| `2_win10_pakete_installieren.bat` | Schritt 2, Windows ohne Internet |
| `3_win10_exe_aus_zip_bauen.bat` | Schritt 3, Windows ohne Internet |
| `_pruefen.py`, `_bauen.py` | werden von den .bat-Dateien aufgerufen |

## Zwei Arten der Benutzung

- **Art A – ganzer Projektordner:** Das Kit liegt wie im Repo im Projektordner. Keine ZIP nötig.
- **Art B – Kit und Projekt-ZIP:** Nur den Kit-Ordner verwenden und **eine** Projekt-`.zip`
  hineinlegen (z. B. GitHub *Code → Download ZIP*). Nicht selbst entpacken.

Liegt eine `.zip` im Kit-Ordner, wird immer diese gebaut.

## Schritt 1 – Mac (mit Internet)

```bash
cd offline_build_kit
./1_mac_pakete_herunterladen.sh
```

Falls „permission denied“ erscheint: `bash 1_mac_pakete_herunterladen.sh`.
Am Ende muss **FERTIG** stehen. Danach den Ordner auf den Windows-PC kopieren
(Art A den Projektordner, Art B den Kit-Ordner mit ZIP), am besten in einen kurzen Pfad wie `C:\kit`.

## Schritt 2 – Windows (ohne Internet)

Doppelklick auf `2_win10_pakete_installieren.bat`. Fehlt Python 3.13 (64-Bit), bietet das Skript
die Installation aus `offline_pakete` an.

## Schritt 3 – Windows (ohne Internet)

Doppelklick auf `3_win10_exe_aus_zip_bauen.bat`: Tests, Bau, Selbsttest der exe. Ergebnis:

```
fertige_exe/
├── Cupra-Dashboard-MK1-v<Version>-windows.exe
└── Cupra-Dashboard-MK1-v<Version>-windows.zip
```

Der **Bau** geht ohne Internet. Das fertige **Dashboard** braucht zum Abfragen Internet.

## Fehlerbehebung

| Meldung | Lösung |
|---|---|
| Python 3.13 wurde nicht gefunden | Installer aus `offline_pakete` ausführen |
| `FEHLT:` / `DEFEKT:` | `offline_pakete` erneut kopieren |
| Keine / mehrere .zip-Dateien | genau eine Projekt-ZIP in den Kit-Ordner legen (Art A: keine) |
| Neue Pakete nötig | Schritt 1 und 2 wiederholen |
| Selbsttest der exe schlägt fehl | Virenscanner prüfen (blockiert manchmal frisch gebaute exe) |

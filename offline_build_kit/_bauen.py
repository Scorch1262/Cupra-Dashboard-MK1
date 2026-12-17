"""Schritt 3: exe aus der Projekt-ZIP (oder dem umgebenden Projektordner) bauen.

Entspricht dem GitHub-Workflow: Tests, PyInstaller, Selbsttest der exe, Release-ZIP.
"""

import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

KIT = Path(__file__).resolve().parent
NAME = "Cupra-Dashboard-MK1"
ENDUNG = ".exe" if os.name == "nt" else ""


class Abbruch(Exception):
    pass


def ist_projekt(ordner):
    init = ordner / "cupra" / "__init__.py"
    return (ordner / "app.py").is_file() and init.is_file() and NAME in init.read_text(encoding="utf-8")


def projekt_suchen():
    zips = sorted(KIT.glob("*.zip"))
    if len(zips) > 1:
        raise Abbruch("Mehrere .zip-Dateien im Kit-Ordner: " + ", ".join(z.name for z in zips))
    if not zips:
        if ist_projekt(KIT.parent):
            print("Quelle: umgebender Projektordner")
            return KIT.parent
        raise Abbruch("Keine .zip-Datei gefunden. Die Projekt-.zip neben die Skripte legen.")
    print("Quelle:", zips[0].name)
    ziel = KIT / "projekt"
    shutil.rmtree(ziel, ignore_errors=True)
    with zipfile.ZipFile(zips[0]) as zf:
        zf.extractall(ziel)  # zipfile laesst keine Pfade ausserhalb des Ziels zu
    for app in sorted(ziel.rglob("app.py"), key=lambda p: len(p.parts)):
        if ist_projekt(app.parent):
            return app.parent
    raise Abbruch(f"In {zips[0].name} steckt kein {NAME} (app.py und Ordner cupra fehlen).")


def pakete(datei):
    zeilen = datei.read_text(encoding="utf-8").splitlines()
    return {z.strip() for z in zeilen if z.strip() and not z.startswith("#")}


def pakete_pruefen(projekt):
    """Passt die ZIP noch zu den in Schritt 1 geladenen Paketen?"""
    liste = KIT / "paketliste.txt"
    geladen = pakete(liste) if liste.is_file() else set()
    gebraucht = set()
    for datei in ("requirements.txt", "requirements-build.txt"):
        gebraucht |= pakete(projekt / datei)
    if fehlt := gebraucht - geladen:
        raise Abbruch("Neue Pakete noetig: " + ", ".join(sorted(fehlt))
                      + "\nBitte Schritt 1 (Mac) und Schritt 2 wiederholen.")


def lauf(beschreibung, *befehl, ordner):
    print(f"\n=== {beschreibung} ===", flush=True)
    if subprocess.run([str(b) for b in befehl], cwd=ordner).returncode:
        raise Abbruch(beschreibung + " fehlgeschlagen - siehe Meldungen oben.")


def bauen():
    projekt = projekt_suchen()
    text = (projekt / "cupra" / "__init__.py").read_text(encoding="utf-8")
    treffer = re.search(r'APP_VERSION\s*=\s*"([0-9][0-9A-Za-z.\-]*)"', text)
    if not treffer:
        raise Abbruch("Versionsnummer (APP_VERSION) nicht gefunden.")
    version = treffer.group(1)
    print(f"{NAME} v{version}")
    pakete_pruefen(projekt)

    aus, arbeit = KIT / "fertige_exe", KIT / "build_tmp"
    shutil.rmtree(arbeit, ignore_errors=True)
    aus.mkdir(exist_ok=True)
    python = sys.executable
    lauf("Tests", python, "-m", "unittest", "discover", "-s", "tests", ordner=projekt)
    lauf("exe bauen", python, "-m", "PyInstaller", "--noconfirm", "--onefile", "--console",
         "--name", NAME, "--icon", projekt / "icon.ico",
         "--add-data", f"{projekt / 'web'}{os.pathsep}web",
         "--distpath", arbeit / "dist", "--workpath", arbeit / "work", "--specpath", arbeit,
         projekt / "app.py", ordner=projekt)
    gebaut = arbeit / "dist" / (NAME + ENDUNG)
    lauf("Gebaute exe pruefen", gebaut, "--selbsttest", ordner=arbeit)

    paket = f"{NAME}-v{version}-windows"
    exe = aus / (paket + ENDUNG)
    shutil.copy2(gebaut, exe)
    with zipfile.ZipFile(aus / (paket + ".zip"), "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(gebaut, f"{paket}/{NAME}{ENDUNG}")
        for datei in ("README.md", "CHANGELOG.md", "LIZENZEN.md"):
            zf.write(projekt / datei, f"{paket}/{datei}")
        for datei in sorted((projekt / "docs").rglob("*")):
            if datei.is_file():
                zf.write(datei, f"{paket}/{datei.relative_to(projekt).as_posix()}")
        zf.writestr(f"{paket}/daten/import/", "")
        zf.writestr(f"{paket}/daten/LIESMICH.txt",
                    "Hier speichert das Dashboard Einstellungen und die Zugangsdaten.\r\n")
    shutil.rmtree(arbeit, ignore_errors=True)
    print(f"\nFERTIG:\n  {exe}\n  {aus / (paket + '.zip')}")


if __name__ == "__main__":
    try:
        bauen()
    except (Abbruch, OSError, zipfile.BadZipFile) as fehler:
        print("\n[FEHLER]", fehler)
        sys.exit(1)

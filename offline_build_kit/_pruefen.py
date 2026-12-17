"""Schritt 2: Sind die Dateien beim Kopieren unbeschaedigt geblieben?"""

import hashlib
import sys
from pathlib import Path

ordner = Path(__file__).resolve().parent / "offline_pakete"
fehler = 0
zeilen = (ordner / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
for zeile in zeilen:
    soll, name = zeile.split(maxsplit=1)
    datei = ordner / name.lstrip("*")
    if not datei.is_file():
        print("FEHLT: ", datei.name)
        fehler += 1
    elif hashlib.sha256(datei.read_bytes()).hexdigest() != soll:
        print("DEFEKT:", datei.name)
        fehler += 1
print(f"{len(zeilen) - fehler} von {len(zeilen)} Dateien in Ordnung.")
sys.exit(1 if fehler or not zeilen else 0)

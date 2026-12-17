#!/usr/bin/env bash
# Cupra-Dashboard-MK1 Offline-Build-Kit v1.0.0
# Schritt 1 von 3 - auf dem Mac (mit Internet). Auf dem Mac wird nichts installiert.
if [ -z "${BASH_VERSION:-}" ] || shopt -qo posix; then exec /bin/bash "$0" "$@"; fi
set -u

KIT="$(cd "$(dirname "$0")" && pwd)" || exit 1
PY_FULL="3.13.17"          # Windows-Installer, der mitgeladen wird
ZIEL="$KIT/offline_pakete"
LISTE="$KIT/paketliste.txt"

fehler() { echo; echo "[FEHLER] $*"; exit 1; }

laden() {
    echo "=== Schritt 1: Pakete fuer Windows 64-Bit / Python 3.13 laden ==="
    PYTHON=""
    for c in python3 python; do
        if command -v "$c" >/dev/null 2>&1 && "$c" -m pip --version >/dev/null 2>&1; then PYTHON="$c"; break; fi
    done
    [ -n "$PYTHON" ] || fehler "Kein python3 mit pip gefunden. Bitte von python.org installieren."

    # Paketliste aus dem Projekt: aus der ZIP im Kit-Ordner, sonst aus dem umgebenden Repo.
    shopt -s nullglob
    zips=("$KIT"/*.zip)
    shopt -u nullglob
    [ "${#zips[@]}" -le 1 ] || fehler "Mehrere .zip-Dateien im Kit-Ordner. Bitte nur eine liegen lassen."
    : > "$LISTE" || fehler "Kein Schreibrecht in $KIT"
    for datei in requirements.txt requirements-build.txt; do
        if [ "${#zips[@]}" -eq 1 ]; then
            # Die ZIP kann einen Unterordner enthalten; die Liste des Kits selbst gibt es dort nicht.
            unzip -p "${zips[0]}" "$datei" "*/$datei" 2>/dev/null >> "$LISTE"
        elif [ -f "$KIT/../$datei" ]; then
            cat "$KIT/../$datei" >> "$LISTE"
        fi
        echo >> "$LISTE"
    done
    grep -v "^#" "$LISTE" > "$LISTE.tmp"; mv "$LISTE.tmp" "$LISTE"
    grep -qi "pyinstaller" "$LISTE" \
        || fehler "Projekt nicht gefunden. Die Projekt-.zip neben dieses Skript legen."
    if [ "${#zips[@]}" -eq 1 ]; then echo "Quelle: $(basename "${zips[0]}")"; else echo "Quelle: umgebender Projektordner"; fi

    rm -rf "$ZIEL"
    mkdir -p "$ZIEL" || fehler "Ordner $ZIEL laesst sich nicht anlegen."
    # pip wertet bedingte Abhaengigkeiten anhand des Macs aus - die Windows-Pakete
    # von PyInstaller muessen deshalb ausdruecklich genannt werden.
    { cat "$LISTE"; echo "pefile>=2022.5.30"; echo "pywin32-ctypes>=0.2.1"; } > "$ZIEL/_download.txt"
    "$PYTHON" -m pip download -r "$ZIEL/_download.txt" -d "$ZIEL" \
        --platform win_amd64 --python-version 313 --implementation cp --abi cp313 --abi abi3 --abi none \
        --only-binary=:all: --disable-pip-version-check || fehler "Download der Pakete fehlgeschlagen."
    rm -f "$ZIEL/_download.txt"

    echo "Lade den Python-Installer ${PY_FULL} fuer Windows ..."
    exe="$ZIEL/python-${PY_FULL}-amd64.exe"
    ohne_installer=""
    if [ -f "$KIT/python-${PY_FULL}-amd64.exe" ]; then
        cp "$KIT/python-${PY_FULL}-amd64.exe" "$exe"     # selbst geladener Installer
    elif ! curl -fL --retry 3 --proto '=https' -o "$exe" "https://www.python.org/ftp/python/${PY_FULL}/python-${PY_FULL}-amd64.exe"; then
        rm -f "$exe"; ohne_installer=1
    fi

    ( cd "$ZIEL" && for f in *.whl *.exe; do
          [ -f "$f" ] || continue
          if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$f"; else sha256sum "$f"; fi
      done > SHA256SUMS.txt )

    anzahl=$(ls "$ZIEL"/*.whl 2>/dev/null | wc -l | tr -d ' ')
    [ "$anzahl" -ge 7 ] && [ -s "$ZIEL/SHA256SUMS.txt" ] || fehler "Unvollstaendig: nur $anzahl Pakete."
    echo
    echo "FERTIG: $anzahl Pakete in $ZIEL"
    if [ -n "$ohne_installer" ]; then
        echo "[ACHTUNG] Der Python-Installer fehlt! Falls Windows noch kein Python 3.13 hat:"
        echo "          python-${PY_FULL}-amd64.exe von python.org laden und nach offline_pakete legen."
    fi
    echo "Jetzt den Ordner auf den Windows-PC kopieren (siehe ANLEITUNG.md)."
}

laden 2>&1 | tee "$KIT/protokoll.txt"
exit "${PIPESTATUS[0]}"

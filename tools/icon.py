"""Erzeugt die Programmsymbole (nur beim Ändern des Motivs nötig; braucht Pillow).

Stil wie die anderen Dashboards: dunkle Fläche, Linien in Amber und Türkis, keine Schrift.
Motiv: Kompaktwagen von vorn mit Ladeblitz. Kein Herstellerlogo.
"""

from pathlib import Path

from PIL import Image, ImageDraw

WURZEL = Path(__file__).resolve().parent.parent
BG, AMBER, TEAL = (11, 14, 17), (245, 165, 36), (45, 212, 191)


def zeichnen(n=1024):
    bild = Image.new("RGB", (n, n), BG)
    d = ImageDraw.Draw(bild)
    # Räder
    for x in (222, 702):
        d.rounded_rectangle((x, 830, x + 100, 940), 34, fill=AMBER)
    # Dach als geschlossener Umriss
    d.line([(214, 650), (324, 340), (394, 286), (630, 286), (700, 340), (810, 650)],
           fill=AMBER, width=46, joint="curve")
    # Ladeblitz in der Frontscheibe
    d.polygon([(565, 330), (430, 490), (505, 490), (460, 600), (600, 428), (522, 428)], fill=TEAL)
    d.rounded_rectangle((150, 620, 874, 862), 90, outline=AMBER, width=46)
    # Scheinwerfer
    d.polygon([(232, 700), (400, 728), (372, 772), (242, 748)], fill=TEAL)
    d.polygon([(792, 700), (624, 728), (652, 772), (782, 748)], fill=TEAL)
    mitte = Image.new("RGB", (n, n), BG)
    mitte.paste(bild, (0, -100))
    return mitte


def main():
    gross = zeichnen()
    for name, n in (("icon.png", 64), ("icon-192.png", 192), ("icon-512.png", 512),
                    ("apple-touch-icon.png", 180)):
        gross.resize((n, n), Image.LANCZOS).save(WURZEL / "web" / name)
    # Eigener Name für die README, damit kein altes Bild aus dem Zwischenspeicher erscheint.
    gross.resize((192, 192), Image.LANCZOS).save(WURZEL / "docs" / "symbol.png")
    gross.resize((256, 256), Image.LANCZOS).save(
        WURZEL / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


if __name__ == "__main__":
    main()

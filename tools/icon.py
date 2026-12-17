"""Erzeugt die Programmsymbole (nur beim Ändern des Motivs nötig; braucht Pillow).

Motiv: kupferfarbene Fläche, Kompaktwagen von vorn, Blitz und Schriftzug RAVAL.
Bewusst hell und ohne Herstellerlogo, damit es sich auf dem iPad von den
anderen Dashboards unterscheidet.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WURZEL = Path(__file__).resolve().parent.parent
BG, KUPFER, KUPFER2, TEAL = (11, 14, 17), (196, 122, 86), (150, 86, 60), (45, 212, 191)


def schrift(groesse):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(name, groesse)
        except OSError:
            pass
    return ImageFont.load_default(groesse)


def zeichnen(n=1024):
    bild = Image.new("RGB", (n, n), KUPFER)
    d = ImageDraw.Draw(bild)
    d.polygon([(0, 760), (n, 560), (n, n), (0, n)], fill=KUPFER2)
    d.polygon([(590, 60), (385, 350), (505, 350), (430, 560), (660, 245), (535, 245)], fill=BG)
    # Auto von vorn
    for x in (232, 712):
        d.rounded_rectangle((x, 690, x + 80, 800), 26, fill=BG)
    d.polygon([(262, 610), (340, 470), (400, 440), (624, 440), (684, 470), (762, 610)], fill=BG)
    d.rounded_rectangle((192, 590, 832, 750), 60, fill=BG)
    d.polygon([(340, 578), (388, 494), (418, 478), (606, 478), (636, 494), (684, 578)], fill=KUPFER)
    d.polygon([(232, 640), (375, 666), (345, 698), (240, 678)], fill=TEAL)
    d.polygon([(792, 640), (649, 666), (679, 698), (784, 678)], fill=TEAL)
    d.text((512, 892), "RAVAL", font=schrift(150), fill=(255, 255, 255), anchor="mm")
    return bild


def main():
    gross = zeichnen()
    for name, n in (("icon.png", 64), ("icon-192.png", 192), ("icon-512.png", 512),
                    ("apple-touch-icon.png", 180)):
        gross.resize((n, n), Image.LANCZOS).save(WURZEL / "web" / name)
    gross.resize((256, 256), Image.LANCZOS).save(
        WURZEL / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


if __name__ == "__main__":
    main()

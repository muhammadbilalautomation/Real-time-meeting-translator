"""Create the original two-way conversation mark for Windows and the app UI."""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parent
SIZE = 1024


def bubble(canvas, rect, radius, fill, tail, shadow_offset=(0, 24)):
    shape = Image.new("L", (SIZE, SIZE))
    draw = ImageDraw.Draw(shape)
    draw.rounded_rectangle(rect, radius=radius, fill=255)
    draw.polygon(tail, fill=255)
    shadow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    shadow_mask = Image.new("L", (SIZE, SIZE))
    shadow_mask.paste(shape, shadow_offset)
    shadow_mask = shadow_mask.filter(ImageFilter.GaussianBlur(34))
    shadow.paste((0, 0, 0, 100), (0, 0, SIZE, SIZE), shadow_mask)
    canvas.alpha_composite(shadow)
    ink = Image.new("RGBA", (SIZE, SIZE), fill)
    canvas.paste(ink, (0, 0), shape)


def main():
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    background = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pixels = background.load()
    for y in range(SIZE):
        for x in range(SIZE):
            glow = max(0, 1 - ((x - 780) ** 2 + (y - 210) ** 2) ** .5 / 850)
            pixels[x, y] = (int(12 + 15 * glow), int(23 + 27 * glow),
                            int(43 + 36 * glow), 255)
    mask = Image.new("L", (SIZE, SIZE))
    ImageDraw.Draw(mask).rounded_rectangle((35, 35, 989, 989), radius=235, fill=255)
    image.paste(background, (0, 0), mask)

    bubble(image, (166, 197, 698, 562), 135, (66, 215, 192, 255),
           ((257, 525), (260, 665), (415, 544)))
    bubble(image, (350, 447, 856, 797), 130, (165, 149, 244, 255),
           ((679, 770), (813, 881), (772, 750)))

    draw = ImageDraw.Draw(image)
    for x, height in ((290, 75), (379, 150), (468, 113), (557, 66)):
        draw.rounded_rectangle((x - 22, 380 - height / 2, x + 22, 380 + height / 2),
                               radius=22, fill=(255, 255, 255, 247))
    for x, height in ((485, 60), (568, 127), (651, 92), (734, 57)):
        draw.rounded_rectangle((x - 20, 621 - height / 2, x + 20, 621 + height / 2),
                               radius=20, fill=(255, 255, 255, 245))
    image.save(ROOT / "app-icon.png")
    image.save(ROOT / "app-icon.ico", sizes=[(16, 16), (24, 24), (32, 32),
                                              (48, 48), (64, 64), (128, 128),
                                              (256, 256)])
    print(ROOT / "app-icon.ico")


if __name__ == "__main__":
    main()

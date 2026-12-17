"""Create the small diagnostic font."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def error_font():
    data = bytearray()
    font = ImageFont.load_default()
    for code in range(32, 128):
        image = Image.new('L', (14, 16))
        ImageDraw.Draw(image).text((0, 0), chr(code), font=font, fill=255)
        if image.getbbox():
            x0, y0, x1, y1 = image.getbbox()
            image = image.crop((x0, y0, x1, y1))
            image = image.resize((min(7, image.width), min(7, image.height)))
        for y in range(8):
            bits = 0
            if y < image.height:
                for x in range(min(image.width, 8)):
                    bits |= (image.getpixel((x, y)) > 80) << (7 - x)
            data.extend((bits, bits))
    return data


if __name__ == '__main__':
    fontpath = Path('build/data/font/fixed8x8.gfx_font.tiles')
    fontpath.parent.mkdir(parents=True, exist_ok=True)
    fontpath.write_bytes(error_font())

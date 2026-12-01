from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

from cores import GALLERY_COLOURS, THEMES, profile_accent
from imagens import png


GALLERY_LAYOUTS = {
    "referencia": ("Mosaico da referência", (
        (26, 254, 226, 229), (264, 254, 390, 229), (666, 254, 308, 414),
        (26, 495, 400, 173), (438, 495, 216, 173),
    )),
    "capa": ("Capa horizontal", (
        (26, 254, 948, 242), (26, 508, 228, 160), (266, 508, 228, 160),
        (506, 508, 228, 160), (746, 508, 228, 160),
    )),
    "retrato": ("Retrato em destaque", (
        (26, 254, 384, 414), (422, 254, 270, 201), (704, 254, 270, 201),
        (422, 467, 270, 201), (704, 467, 270, 201),
    )),
    "dupla": ("Duas grandes e três pequenas", (
        (26, 254, 468, 226), (506, 254, 468, 226), (26, 492, 308, 176),
        (346, 492, 308, 176), (666, 492, 308, 176),
    )),
    "faixa": ("Faixa horizontal inferior", (
        (26, 254, 228, 190), (266, 254, 228, 190), (506, 254, 228, 190),
        (746, 254, 228, 190), (26, 456, 948, 212),
    )),
}


def gallery(highlights, posts, theme, layout="referencia", colour=None):
    background, placeholder, ink, _ = THEMES[theme]
    accent = profile_accent(theme, colour)
    canvas = Image.new("RGB", (1000, 694), background)
    draw = ImageDraw.Draw(canvas)
    label = ImageFont.load_default(size=22)
    heading = ImageFont.load_default(size=24)

    def tile(box, data, radius, circle=False, fill=None):
        x, y, w, h = box
        mask = Image.new("L", (w, h))
        mask_draw = ImageDraw.Draw(mask)
        if circle:
            mask_draw.ellipse((0, 0, w - 1, h - 1), fill=255)
        else:
            mask_draw.rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
        canvas.paste(fill or placeholder, (x, y, x + w, y + h), mask)
        if data:
            inset = 8 if fill else 0
            width, height = w - 2 * inset, h - 2 * inset
            if inset:
                mask = Image.new("L", (width, height))
                ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius - inset, fill=255)
            with Image.open(BytesIO(data)) as source:
                img = ImageOps.fit(source.convert("RGB"), (width, height))
            canvas.paste(img, (x + inset, y + inset), mask)
        elif circle:
            cx, cy = x + w // 2, y + h // 2
            draw.line((cx - 10, cy, cx + 10, cy), fill=ink, width=3)
            draw.line((cx, cy - 10, cx, cy + 10), fill=ink, width=3)

    draw.text((26, 16), "Destaques", font=heading, fill=ink)
    circles = [*highlights, ("Adicionar", None)]
    for index, (title, image) in enumerate(circles):
        x = 78 + 190 * index
        draw.ellipse((x - 3, 53, x + 111, 167), outline=accent, width=2)
        tile((x, 56, 108, 108), image, 0, circle=True)
        short = title if len(title) <= 15 else title[:14] + "…"
        draw.text((x + 54, 179), short, font=label, fill=ink, anchor="mt")

    draw.text((26, 218), "Publicações", font=heading, fill=ink)
    frame_fill = accent if colour in GALLERY_COLOURS else None
    for index, box in enumerate(GALLERY_LAYOUTS[layout][1]):
        tile(box, posts[index] if index < len(posts) else None, 20, fill=frame_fill)
    return png(canvas)

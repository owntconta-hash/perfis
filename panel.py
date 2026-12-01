from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


def png(image):
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()


THEMES = {
    "claro": ("#f6f4ef", "#dce8e3", "#20464d", "#438c80"),
    "escuro": ("#152126", "#263b40", "#e2efec", "#78c4b6"),
}
GALLERY_COLOURS = {
    "preto": ("Preto", "#111111"),
    "branco": ("Branco", "#FFFFFF"),
    "vermelho": ("Vermelho", "#E53935"),
    "amarelo": ("Amarelo", "#FFD328"),
    "azul": ("Azul", "#2865DA"),
    "verde": ("Verde", "#289450"),
    "rosa": ("Rosa", "#EB68A1"),
    "roxo": ("Roxo", "#793DB7"),
    "laranja": ("Laranja", "#F48A27"),
    "lilas": ("Lilás", "#BD9AE8"),
    "menta": ("Verde-menta", "#A0E3C6"),
    "amarelo_claro": ("Amarelo-claro", "#FFF1AD"),
    "azul_escuro": ("Azul-escuro", "#173468"),
    "azul_claro": ("Azul-claro", "#A8D7F5"),
}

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

FRAMES = {
    "gradiente": ((32, 99, 111), (69, 161, 146), (214, 161, 94)),
    "lilas": ((118, 74, 154), (173, 129, 213), (228, 193, 235)),
    "dourada": ((153, 93, 39), (232, 174, 84), (247, 219, 152)),
}

def avatar_with_ring(data, frame, verified):
    size = 384
    ring = Image.new("RGBA", (size, size))
    colours = FRAMES.get(frame, FRAMES["gradiente"])
    draw = ImageDraw.Draw(ring)
    for y in range(size):
        position = 2 * y / size
        index = int(position)
        fraction = position - index
        colour = tuple(round(a + (b - a) * fraction)
                       for a, b in zip(colours[index], colours[index + 1]))
        draw.line((0, y, size, y), fill=colour)
    mask = Image.new("L", ring.size)
    draw = ImageDraw.Draw(mask)
    draw.ellipse((1, 1, size - 2, size - 2), fill=255)
    draw.ellipse((13, 13, size - 14, size - 14), fill=0)
    if frame != "sem":
        ring.putalpha(mask)
    else:
        ring = Image.new("RGBA", ring.size)
    with Image.open(BytesIO(data)) as avatar:
        ring.alpha_composite(avatar.convert("RGBA").resize((348, 348)), (18, 18))
    if verified:
        with Image.open(Path(__file__).with_name("selo-verificado.webp")) as badge:
            ring.alpha_composite(badge.convert("RGBA").resize((124, 124), Image.Resampling.LANCZOS), (258, 256))
    return png(ring)


def gallery(highlights, posts, theme, layout="referencia", colour=None):
    background, placeholder, ink, accent = THEMES[theme]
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
    frame_fill = GALLERY_COLOURS[colour][1] if colour else None
    for index, box in enumerate(GALLERY_LAYOUTS[layout][1]):
        tile(box, posts[index] if index < len(posts) else None, 20, fill=frame_fill)
    return png(canvas)

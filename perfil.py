from io import BytesIO

from PIL import Image, ImageDraw

from cores import FRAMES, VERIFICATION_BLUE
from imagens import BADGE_PATH, png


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
        if BADGE_PATH.is_file():
            with Image.open(BADGE_PATH) as source:
                badge = source.convert("RGBA").resize((124, 124), Image.Resampling.LANCZOS)
        else:
            badge = Image.new("RGBA", (124, 124))
            mark = ImageDraw.Draw(badge)
            mark.ellipse((6, 6, 117, 117), fill=VERIFICATION_BLUE)
            mark.line([(32, 62), (52, 82), (91, 43)], fill="white", width=10, joint="curve")
        ring.alpha_composite(badge, (258, 256))
    return png(ring)

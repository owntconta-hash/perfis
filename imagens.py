from io import BytesIO
from pathlib import Path

ICON_DIR = Path(__file__).with_name("icones")
BADGE_PATH = Path(__file__).with_name("selo-verificado.webp")


def png(image):
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()

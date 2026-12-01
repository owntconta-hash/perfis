from io import BytesIO
from ipaddress import ip_address
from pathlib import Path
import re
import socket

import aiohttp
from aiohttp.resolver import ThreadedResolver
from yarl import URL

ICON_DIR = Path(__file__).with_name("icones")
BADGE_PATH = Path(__file__).with_name("selo-verificado.webp")
IMAGE_LIMIT = 8 * 1024 * 1024


class ImageDownloadError(ValueError):
    pass


class PublicImageResolver(ThreadedResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        addresses = await super().resolve(host, port, family)
        public = []
        for address in addresses:
            ip = ip_address(address["host"])
            if ip.is_global and not ip.is_multicast and not ip.is_reserved:
                public.append(address)
        if not public:
            raise OSError("O domínio não tem endereço público permitido.")
        return public


async def download_image(value):
    try:
        url = URL(value)
        if (url.scheme != "https" or not url.raw_host or url.port != 443
                or url.raw_user is not None or url.raw_password is not None
                or not re.fullmatch(r"[a-z0-9.-]+\.[a-z][a-z0-9-]*", url.raw_host)):
            raise ValueError
    except ValueError as exc:
        raise ImageDownloadError("Informe um link direto HTTPS de um site público.") from exc

    try:
        # Resolve once and connect only to the returned public IPv4 addresses.
        connector = aiohttp.TCPConnector(resolver=PublicImageResolver(), family=socket.AF_INET)
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            async with session.get(url, allow_redirects=False) as response:
                if response.status != 200:
                    raise ImageDownloadError("Use o link direto da imagem, sem redirecionamento.")
                data = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    if len(data) + len(chunk) > IMAGE_LIMIT:
                        raise ImageDownloadError("Cada imagem pode ter até 8 MB.")
                    data.extend(chunk)
                return data
    except (aiohttp.ClientError, TimeoutError) as exc:
        raise ImageDownloadError("Não foi possível baixar a foto. Confira o link ou envie um anexo.") from exc


def png(image):
    output = BytesIO()
    image.save(output, "PNG")
    return output.getvalue()

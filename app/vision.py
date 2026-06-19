import base64
import json
import logging
import os

import requests
from anthropic import Anthropic

from app.scrapers.base import ScrapedProduct

logger = logging.getLogger(__name__)

VISION_MODEL = os.environ.get("ANTHROPIC_VISION_MODEL", "claude-sonnet-4-6")

PROMPT = (
    "Esta imagem é uma página de encarte/folheto promocional de um supermercado. "
    "Extraia TODOS os produtos visíveis com seus preços. Responda apenas com JSON "
    "puro (sem markdown, sem texto extra), no formato exato: "
    '{"products": [{"name": "...", "brand": "...", "price": 0.00, "unit": "..."}]}. '
    "Use ponto decimal para o preço (nunca vírgula). Ignore itens sem preço visível "
    "ou que sejam apenas propaganda institucional/banner sem produto associado."
)


def _client() -> Anthropic:
    return Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


EXTENSION_MEDIA_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def _guess_media_type(image_url: str, content_type_header: str) -> str:
    # alguns CDNs (ex: cloudfront usado pelo Assaí) servem imagens com
    # Content-Type genérico ("binary/octet-stream"), então a extensão da
    # URL é mais confiável que o header.
    path = image_url.split("?")[0].lower()
    for ext, media_type in EXTENSION_MEDIA_TYPES.items():
        if path.endswith(ext):
            return media_type
    header = content_type_header.split(";")[0].strip().lower()
    return header if header in EXTENSION_MEDIA_TYPES.values() else "image/jpeg"


def extract_products_from_image(image_url: str) -> list[ScrapedProduct]:
    response = requests.get(image_url, timeout=30)
    response.raise_for_status()
    image_b64 = base64.b64encode(response.content).decode("utf-8")
    media_type = _guess_media_type(image_url, response.headers.get("Content-Type", ""))

    message = _client().messages.create(
        model=VISION_MODEL,
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": image_b64},
                    },
                    {"type": "text", "text": PROMPT},
                ],
            }
        ],
    )

    text = "".join(block.text for block in message.content if block.type == "text").strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[len("json"):] if text.startswith("json") else text
    text = text.strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        logger.warning("Resposta da visão não é JSON válido para %s: %.200s", image_url, text)
        return []

    products: list[ScrapedProduct] = []
    for item in data.get("products", []):
        try:
            products.append(
                ScrapedProduct(
                    name=item["name"],
                    price=float(item["price"]),
                    unit=item.get("unit"),
                    brand=item.get("brand"),
                )
            )
        except (KeyError, TypeError, ValueError):
            logger.warning("Item de imagem ignorado por formato inválido: %s", item)
    return products

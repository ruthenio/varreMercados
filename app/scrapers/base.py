import logging
import os
from dataclasses import dataclass
from typing import Optional

from firecrawl import FirecrawlApp

logger = logging.getLogger(__name__)

# Schema usado pelo Firecrawl (extração via LLM) para transformar a página
# renderizada em uma lista estruturada de produtos.
EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "products": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "brand": {"type": "string"},
                    "price": {"type": "number"},
                    "unit": {"type": "string"},
                },
                "required": ["name", "price"],
            },
        }
    },
    "required": ["products"],
}

EXTRACT_PROMPT = (
    "Extraia todos os produtos exibidos nesta página de resultado de busca, "
    "com nome do produto, marca (se houver), preço em reais (apenas o número) "
    "e unidade/embalagem (se houver). Ignore produtos sem preço visível."
)

DEBUG_SCREENSHOTS = os.environ.get("DEBUG_SCREENSHOTS", "").lower() in ("1", "true")


@dataclass
class ScrapedProduct:
    name: str
    price: float
    unit: Optional[str] = None
    brand: Optional[str] = None


class BaseScraper:
    """
    Scraper genérico baseado em Firecrawl `actions`: navega até a home/URL da
    loja, executa os passos necessários para definir a localização/loja e
    realizar a busca do produto, e então extrai a lista de produtos da página
    final renderizada.

    As ações de cada rede (seletores de clique/escrita) são definidas em
    `build_actions` nas subclasses. Esses seletores foram inferidos a partir
    de screenshots reais dos sites e podem precisar de ajuste fino caso o
    layout do site mude — veja o README, seção "Depurando seletores".
    """

    chain: str = "base"

    def __init__(self, firecrawl: FirecrawlApp):
        self.firecrawl = firecrawl

    def build_actions(self, store: dict, search_term: str) -> list[dict]:
        raise NotImplementedError

    def search(self, store: dict, search_term: str) -> list[ScrapedProduct]:
        actions = self.build_actions(store, search_term)
        formats = ["extract"]
        if DEBUG_SCREENSHOTS:
            formats.append("screenshot")

        result = self.firecrawl.scrape_url(
            store["base_url"],
            params={
                "formats": formats,
                "actions": actions,
                "extract": {"schema": EXTRACT_SCHEMA, "prompt": EXTRACT_PROMPT},
            },
        )

        if DEBUG_SCREENSHOTS:
            self._save_debug_screenshot(result, store, search_term)

        return self._parse_result(result, store, search_term)

    def _parse_result(self, result: dict, store: dict, search_term: str) -> list[ScrapedProduct]:
        extracted = result.get("extract") or {}
        items = extracted.get("products", []) if isinstance(extracted, dict) else []

        products: list[ScrapedProduct] = []
        for item in items:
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
                logger.warning("Item ignorado por formato inválido: %s", item)

        if not products:
            logger.warning(
                "Nenhum produto encontrado para '%s' em %s (%s). "
                "Os seletores de ação podem precisar de ajuste — "
                "rode com DEBUG_SCREENSHOTS=1 para inspecionar visualmente.",
                search_term,
                store["name"],
                self.chain,
            )
        return products

    def _save_debug_screenshot(self, result: dict, store: dict, search_term: str) -> None:
        screenshot_url = result.get("screenshot")
        if screenshot_url:
            logger.info(
                "Screenshot de depuração para '%s' em %s: %s",
                search_term,
                store["name"],
                screenshot_url,
            )

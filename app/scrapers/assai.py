import logging
import re

from firecrawl import FirecrawlApp

from app.scrapers.base import ScrapedProduct
from app.vision import extract_products_from_image

logger = logging.getLogger(__name__)

FLYER_IMAGE_RE = re.compile(r'<a\s+href="([^"]+?\.(?:jpe?g|png|webp))"\s+data-fancybox="ofertas"')

NUM_JORNAL_TABS = 7


class AssaiScraper:
    """
    O site institucional do Assaí não tem busca de produtos: ele só expõe o
    "Jornal de Ofertas" semanal como imagens de encarte (sem texto). Fluxo
    confirmado via app/debug_probe.py contra o DOM real:

    1. O seletor de loja é um modal FancyBox (`#seletor-loja`) que começa
       oculto (`display:none`) — é preciso clicar no link `a.seletor-loja`
       ("Escolha uma Loja") para abri-lo.
    2. `<select class="estado">` e `<select class="loja">` são selects
       nativos cujas opções de loja são populadas via JS só depois que o
       estado é escolhido — não dá pra "escrever" neles, então o valor é
       setado via `executeJavascript` disparando um evento `change` (que é
       o que o site escuta para popular/habilitar os campos seguintes).
    3. O botão "Confirmar" só habilita depois que o `change` do select de
       loja é processado.
    4. As 7 abas "Jornal de Ofertas N" trocam o conteúdo de um carrossel
       (slick.js) via JS, sem navegação — por isso usamos uma action do
       tipo `scrape` depois de cada clique de aba, que tira uma "foto" do
       HTML naquele exato estado (sem isso, só veríamos o estado final).
    5. As imagens de cada página do encarte ficam em
       `<a href="..." data-fancybox="ofertas"><img ...></a>` — funciona
       tanto para imagens hospedadas em assai.com.br quanto em um CDN
       (cloudfront) usado por campanhas de parceiros.
    """

    chain = "assai"

    def __init__(self, firecrawl: FirecrawlApp):
        self.firecrawl = firecrawl

    def _build_actions(self, store: dict) -> list[dict]:
        actions = [
            {"type": "wait", "milliseconds": 2000},
            {"type": "click", "selector": "a.seletor-loja"},
            {"type": "wait", "milliseconds": 1500},
            {
                "type": "executeJavascript",
                "script": (
                    "document.querySelector('select.estado').value="
                    f"'{store['estado_value']}'; "
                    "document.querySelector('select.estado')"
                    ".dispatchEvent(new Event('change',{bubbles:true}));"
                ),
            },
            {"type": "wait", "milliseconds": 2500},
            {
                "type": "executeJavascript",
                "script": (
                    "var s=document.querySelector('select.loja'); "
                    f"s.value='{store['loja_value']}'; "
                    "s.dispatchEvent(new Event('change',{bubbles:true}));"
                ),
            },
            {"type": "wait", "milliseconds": 1500},
            {"type": "click", "selector": "button.confirmar"},
            {"type": "wait", "milliseconds": 3000},
        ]
        for n in range(1, NUM_JORNAL_TABS + 1):
            actions.append({"type": "click", "selector": f".ofertas-tab button:nth-child({n})"})
            actions.append({"type": "wait", "milliseconds": 1200})
            actions.append({"type": "scrape"})
        return actions

    def collect_offers(self, store: dict) -> list[ScrapedProduct]:
        actions = self._build_actions(store)
        result = self.firecrawl.scrape_url(
            store["base_url"],
            params={"formats": ["markdown"], "actions": actions},
        )

        scrapes = (result.get("actions") or {}).get("scrapes", [])
        image_urls: list[str] = []
        for snapshot in scrapes:
            html = snapshot.get("html", "")
            image_urls.extend(FLYER_IMAGE_RE.findall(html))
        image_urls = list(dict.fromkeys(image_urls))  # remove duplicatas, preserva ordem

        if not image_urls:
            logger.warning(
                "Nenhuma imagem de encarte encontrada para %s. "
                "Os seletores da loja/abas podem ter mudado — "
                "rode app/debug_probe.py para inspecionar.",
                store["name"],
            )
            return []

        logger.info("%d página(s) de encarte encontradas para %s", len(image_urls), store["name"])

        products: list[ScrapedProduct] = []
        for url in image_urls:
            try:
                products.extend(extract_products_from_image(url))
            except Exception:
                logger.exception("Falha ao processar imagem do encarte: %s", url)
        return products

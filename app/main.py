import argparse
import logging
import os

import yaml
from dotenv import load_dotenv
from firecrawl import FirecrawlApp

from app.db.models import PriceSnapshot, Store
from app.db.session import get_engine, get_session_factory, init_db
from app.scrapers.assai import AssaiScraper
from app.scrapers.atacadao import AtacadaoScraper

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

SCRAPERS = {
    "atacadao": AtacadaoScraper,
    "assai": AssaiScraper,
}


def load_yaml(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_or_create_store(session, store_cfg: dict) -> Store:
    store = session.query(Store).filter_by(name=store_cfg["name"]).one_or_none()
    if store is None:
        store = Store(
            chain=store_cfg["chain"],
            name=store_cfg["name"],
            address=store_cfg.get("address"),
            url=store_cfg["base_url"],
        )
        session.add(store)
        session.flush()
    return store


def run(stores_path: str, products_path: str) -> None:
    load_dotenv()
    firecrawl = FirecrawlApp(api_key=os.environ["FIRECRAWL_API_KEY"])

    stores_cfg = load_yaml(stores_path)["stores"]
    products_cfg = load_yaml(products_path)["products"]

    engine = get_engine()
    init_db(engine)
    session_factory = get_session_factory(engine)

    with session_factory() as session:
        for store_cfg in stores_cfg:
            scraper_cls = SCRAPERS.get(store_cfg["chain"])
            if scraper_cls is None:
                logger.warning("Rede desconhecida: %s", store_cfg["chain"])
                continue

            scraper = scraper_cls(firecrawl)
            store = get_or_create_store(session, store_cfg)

            if store_cfg["chain"] == "assai":
                # O Assaí não tem busca de produtos: o encarte semanal já traz
                # tudo que está disponível, então a coleta roda uma vez por
                # loja (não uma vez por termo de products.yaml).
                logger.info("Coletando encarte semanal de %s", store_cfg["name"])
                try:
                    results = scraper.collect_offers(store_cfg)
                except Exception:
                    logger.exception("Falha ao coletar encarte de %s", store_cfg["name"])
                    continue

                for product in results:
                    session.add(
                        PriceSnapshot(
                            store_id=store.id,
                            search_term="encarte-semanal",
                            product_name=product.name,
                            brand=product.brand,
                            price=product.price,
                            unit=product.unit,
                            source_url=store_cfg["base_url"],
                        )
                    )
                session.commit()
                continue

            for term in products_cfg:
                logger.info("Buscando '%s' em %s", term, store_cfg["name"])
                try:
                    results = scraper.search(store_cfg, term)
                except Exception:
                    logger.exception("Falha ao buscar '%s' em %s", term, store_cfg["name"])
                    continue

                for product in results:
                    session.add(
                        PriceSnapshot(
                            store_id=store.id,
                            search_term=term,
                            product_name=product.name,
                            brand=product.brand,
                            price=product.price,
                            unit=product.unit,
                            source_url=store_cfg["base_url"],
                        )
                    )
                session.commit()

    logger.info("Coleta finalizada.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Varre preços de supermercados em Fortaleza")
    parser.add_argument("--stores", default="config/stores.yaml")
    parser.add_argument("--products", default="config/products.yaml")
    args = parser.parse_args()
    run(args.stores, args.products)

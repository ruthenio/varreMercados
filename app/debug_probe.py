"""
Utilitário de depuração: faz um scrape simples (sem `actions`) de uma URL e
imprime o markdown renderizado + um link de screenshot, para inspecionar o
DOM real da página e corrigir os seletores usados em app/scrapers/*.py.

Uso:
    python -m app.debug_probe https://www.atacadao.com.br/
    python -m app.debug_probe https://www.atacadao.com.br/ '[{"type":"click","selector":"button"}]'
"""
import json
import os
import sys

from dotenv import load_dotenv
from firecrawl import FirecrawlApp


def main() -> None:
    load_dotenv()
    url = sys.argv[1] if len(sys.argv) > 1 else "https://www.atacadao.com.br/"
    actions = json.loads(sys.argv[2]) if len(sys.argv) > 2 else None

    params = {"formats": ["markdown", "rawHtml", "screenshot"]}
    if actions:
        params["actions"] = actions

    app = FirecrawlApp(api_key=os.environ["FIRECRAWL_API_KEY"])
    result = app.scrape_url(url, params=params)

    print("URL:", url)
    print("Screenshot:", result.get("screenshot"))

    html = result.get("rawHtml") or ""
    html_path = "/tmp/probe.html"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"HTML salvo em {html_path} ({len(html)} chars)")

    print("\n---MARKDOWN (primeiros 8000 caracteres)---\n")
    print((result.get("markdown") or "")[:8000])


if __name__ == "__main__":
    main()

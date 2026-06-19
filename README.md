# varreMercados

Coleta preços de produtos em supermercados de Fortaleza-CE (Atacadão e Assaí)
usando [Firecrawl](https://firecrawl.dev) para renderizar/interagir com os
sites (que carregam preços via JavaScript, dependentes de loja/CEP
selecionado), e grava os resultados em PostgreSQL.

## Por que Firecrawl e não um request HTTP simples?

Ambos os sites são SPAs (Atacadão usa Next.js/VTEX FastStore; Assaí também
renderiza no cliente) e só mostram produtos/preços depois que uma loja ou CEP
é definido via um modal/JS — um `requests.get` simples retorna a página vazia
("0 produto encontrado"). O Firecrawl abre a página num browser real e
permite executar `actions` (clicar, digitar, esperar) antes de extrair os
dados, o que é necessário aqui.

Atacadão é varrido por busca textual (um termo de `config/products.yaml` por
vez). O Assaí não tem busca de produtos no site — só expõe o "Jornal de
Ofertas" semanal como imagens de encarte — então sua coleta roda uma vez por
loja e usa a API da Anthropic (Claude, com visão) para ler produtos e preços
direto das imagens do encarte.

## Setup

```bash
cp .env.example .env
# edite .env e coloque FIRECRAWL_API_KEY e ANTHROPIC_API_KEY

docker compose up -d   # sobe o Postgres local (porta 5469 -> 5432 no container)
./run.sh                # cria/usa .venv, instala deps e roda a coleta
```

`run.sh` cria o `.venv` na primeira execução (se não existir), instala as
dependências dentro dele e roda `python -m app.main` usando o python do
venv — não precisa ativar manualmente. Para rodar de novo depois, basta
`./run.sh` outra vez (ele reusa o `.venv` já criado).

Se preferir rodar manualmente:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m app.main
```

Isso cria as tabelas automaticamente (`stores`, `price_snapshots`) e percorre
todas as lojas em `config/stores.yaml` x todos os termos em
`config/products.yaml`, salvando cada produto encontrado.

## Configuração

- `config/stores.yaml`: lojas do Atacadão (com CEP da região) e do Assaí (com
  URL específica da loja) em Fortaleza. Adicione/remova lojas livremente.
- `config/products.yaml`: lista de termos de busca. Edite à vontade.

## Como funciona cada loja

**Atacadão** (`app/scrapers/atacadao.py`): clica no botão de localização,
digita o CEP da loja, espera a lista de "lojas próximas" carregar, confirma,
clica na busca e digita o termo do produto. Os seletores foram validados
contra o DOM real (não são um chute) usando `app/debug_probe.py`.

**Assaí** (`app/scrapers/assai.py`): o site não tem busca de produtos, só o
encarte semanal em imagem. O fluxo abre o modal de escolha de loja (que
começa oculto), seta os `<select>` de estado/loja via JavaScript (são
populados via AJAX, não dá pra "escrever" neles), confirma, e percorre as 7
abas "Jornal de Ofertas" capturando uma imagem por página via uma action
`scrape` intermediária do Firecrawl. Cada imagem é então enviada para a API
da Anthropic (`app/vision.py`) que lê os produtos e preços visíveis. Por não
ter busca, a coleta do Assaí roda uma vez por loja (ignora
`config/products.yaml`) e marca cada preço com `search_term=encarte-semanal`.

Sites de e-commerce mudam o layout com frequência — se uma busca do Atacadão
retornar 0 produtos, ou o Assaí não achar nenhuma imagem de encarte, o log
vai avisar. Para depurar visualmente, use o probe:

```bash
.venv/bin/python -m app.debug_probe https://www.atacadao.com.br/
.venv/bin/python -m app.debug_probe https://www.atacadao.com.br/ '[{"type":"click","selector":"button"}]'
```

Ele salva o HTML renderizado em `/tmp/probe.html` e imprime a URL de um
screenshot tirado pelo Firecrawl — útil pra achar o seletor certo quando algo
quebrar. Para o Atacadão especificamente, também dá pra rodar com
`DEBUG_SCREENSHOTS=1 ./run.sh` para logar um screenshot a cada busca.

## Consultando os preços coletados

```sql
SELECT s.name AS loja, p.search_term, p.product_name, p.price, p.unit, p.scraped_at
FROM price_snapshots p
JOIN stores s ON s.id = p.store_id
ORDER BY p.scraped_at DESC;
```

## Estrutura

```
app/
  db/models.py        # Store, PriceSnapshot (SQLAlchemy)
  db/session.py        # engine/sessão a partir de DATABASE_URL
  scrapers/base.py     # lógica comum do Atacadão: chama Firecrawl, parseia o extract
  scrapers/atacadao.py # ações de busca por produto do Atacadão
  scrapers/assai.py    # ações de seleção de loja + varredura do encarte (Assaí)
  vision.py            # OCR/extração estruturada das imagens do encarte via Claude
  debug_probe.py        # utilitário pra inspecionar HTML/screenshot real de uma URL
  main.py              # orquestra: lojas x produtos (Atacadão) ou loja única (Assaí)
config/
  stores.yaml
  products.yaml
docker-compose.yml      # Postgres local
```

from app.scrapers.base import BaseScraper


class AtacadaoScraper(BaseScraper):
    """
    Fluxo confirmado via app/debug_probe.py contra o DOM real (rawHtml):
    1. clicar no botão de localização (único botão com a cor `FF6633`,
       texto "Informar Localização") -> abre o modal de CEP.
    2. clicar no input #zipcode e digitar o CEP (a máscara "00000-000" é
       aplicada automaticamente pelo próprio input).
    3. aguardar a lista de "Lojas próximas" carregar (é assíncrona) antes de
       clicar em "Confirmar" — a loja mais próxima já vem pré-selecionada.
    4. clicar na barra de busca (input com atributo `data-fs-search-input`,
       placeholder "Pesquisa por produtos ou marcas") e digitar o produto.
    """

    chain = "atacadao"

    def build_actions(self, store: dict, search_term: str) -> list[dict]:
        return [
            {"type": "click", "selector": "button[class*='FF6633']"},
            {"type": "wait", "milliseconds": 2500},
            {"type": "click", "selector": "#zipcode"},
            {"type": "write", "text": store["postal_code"]},
            {"type": "wait", "milliseconds": 3000},
            {"type": "click", "selector": "[data-test-id='modal__confirm-button']"},
            {"type": "wait", "milliseconds": 3000},
            {"type": "click", "selector": "input[data-fs-search-input='true']"},
            {"type": "write", "text": search_term},
            {"type": "press", "key": "Enter"},
            {"type": "wait", "milliseconds": 3000},
        ]

"""Cria eventos de exemplo, com algumas vendas, para o site não abrir vazio.

Uso: uv run python carga/exemplos.py
"""

import json
import random
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

API = "http://127.0.0.1:8011/api"  # "localhost" perde 2 s por conexão no Windows
# nome, ingressos, quantos compram, quantos entram na lista de espera, numbered seats
EVENTOS = [
    ("Student short film night", 60, 22, 0, True),
    ("Comedy cellar: opening night", 40, 40, 18, True),
    ("Orchestra in the square", 1200, 340, 0, False),
    ("Winter festival: weekend pass", 150, 150, 64, False),
    ("Championship final", 500, 210, 0, True),
]


def enviar(caminho: str, dados: dict) -> dict | None:
    requisicao = urllib.request.Request(
        API + caminho,
        json.dumps(dados).encode(),
        {"Content-Type": "application/json", "Idempotency-Key": str(uuid4())},
    )
    try:
        with urllib.request.urlopen(requisicao) as resposta:
            return json.load(resposta)
    except urllib.error.HTTPError as erro:
        if erro.code == 409:  # esgotou, ou um pagamento recusado devolveu um ingresso
            return None
        raise


with ThreadPoolExecutor(16) as executor:
    for nome, capacidade, compras, espera, seated in EVENTOS:
        evento = enviar("/eventos", {"nome": nome, "capacidade": capacidade, "seated": seated})
        # People prefer the front, but not all of them.
        seats = sorted(range(1, capacidade + 1), key=lambda s: s * random.random())
        for acao, quantidade in (("compras", compras), ("espera", espera)):
            # list() espera todas as compras terminarem antes de formar a fila.
            list(
                executor.map(
                    lambda i, e=evento, a=acao, s=seats: enviar(
                        f"/eventos/{e['id']}/{a}",
                        {"comprador": f"sample-{i}"}
                        | ({"seat": s[i]} if e["seated"] and a == "compras" else {}),
                    ),
                    range(quantidade),
                )
            )
        print(f"Event {evento['id']}: {nome}")

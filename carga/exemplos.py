"""Cria eventos de exemplo, com algumas vendas, para o site não abrir vazio.

Uso: uv run python carga/exemplos.py
"""

import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

API = "http://127.0.0.1:8010/api"  # "localhost" perde 2 s por conexão no Windows
# nome, ingressos, quantos compram, quantos entram na lista de espera
EVENTOS = [
    ("Mostra de curtas universitários", 60, 12, 0),
    ("Stand-up no porão: noite de estreia", 40, 40, 18),
    ("Orquestra na praça", 1200, 340, 0),
    ("Festival de inverno: passaporte de três dias", 150, 150, 64),
    ("Final do campeonato", 500, 210, 0),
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
    for nome, capacidade, compras, espera in EVENTOS:
        evento = enviar("/eventos", {"nome": nome, "capacidade": capacidade})
        for acao, quantidade in (("compras", compras), ("espera", espera)):
            # list() espera todas as compras terminarem antes de formar a fila.
            list(
                executor.map(
                    lambda i, e=evento, a=acao: enviar(
                        f"/eventos/{e['id']}/{a}", {"comprador": f"exemplo-{i}"}
                    ),
                    range(quantidade),
                )
            )
        print(f"Evento {evento['id']}: {nome}")

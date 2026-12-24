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
SOLD_OUT = 1.0
# name, category, cheapest price in cents, and how much of each section is sold.
# "*" stands for the sections not listed.
EVENTS = [
    ("How cities learn to breathe", "talk", 3500, {"front": SOLD_OUT, "*": 0.35}),
    ("Build your first game, live", "online", 1500, {"online": 340}),
    (
        "Midnight orchestra",
        "music",
        6000,
        {"front-floor": 0.6, "floor": 0.3, "box-center": SOLD_OUT, "*": 0.4},
    ),
    ("Championship final", "sports", 4000, {"101": SOLD_OUT, "107": SOLD_OUT, "*": 0.25}),
]
WAITING = 6  # on the waitlist of each sold-out section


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


def orders_of(section: dict, share: float) -> tuple[list[dict], list[dict]]:
    count = round(share * section["capacity"]) if section["capacity"] else int(share)
    seats = [None] * count
    if section["per_row"]:
        # People prefer the front, but not all of them.
        numbers = range(1, section["capacity"] + 1)
        seats = sorted(numbers, key=lambda s: (s + 20) * random.random())[:count]
    place = {"section_id": section["id"]}
    purchases = [place | ({"seat": seat} if seat else {}) for seat in seats]
    return purchases, [place] * WAITING if share == SOLD_OUT else []


with ThreadPoolExecutor(16) as executor:
    for name, category, price, sold in EVENTS:
        event = enviar("/eventos", {"nome": name, "category": category, "price_cents": price})
        orders = [orders_of(s, sold.get(s["code"], sold.get("*"))) for s in event["sections"]]
        # The waitlist only opens after everything is sold.
        for action, position in (("compras", 0), ("espera", 1)):
            wanted = [order for both in orders for order in both[position]]
            random.shuffle(wanted)
            path = f"/eventos/{event['id']}/{action}"
            list(
                executor.map(
                    lambda item, p=path: enviar(p, {"comprador": f"sample-{item[0]}"} | item[1]),
                    enumerate(wanted),
                )
            )
        print(f"Event {event['id']}: {name}")

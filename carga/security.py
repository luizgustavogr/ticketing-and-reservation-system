"""Attacks the running system from outside, as a visitor would, and checks the defenses.

Only the local copy, and only with test data: it creates a few events named "security".
Usage: uv run python carga/security.py
"""

import http.client
import json
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

HOST, PORT, LOAD_TEST_PORT = "127.0.0.1", 8010, 8011
failures = 0


def check(name: str, passed: bool, detail: object = "") -> None:
    global failures
    failures += not passed
    print(f"{'ok  ' if passed else 'FAIL'} {name} {detail if not passed else ''}".rstrip())


def send(method, path, body=None, headers=None, port=PORT):
    connection = http.client.HTTPConnection(HOST, port, timeout=20)
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    try:
        connection.request(
            method, path, data, {"Content-Type": "application/json", **(headers or {})}
        )
        answer = connection.getresponse()
        return answer.status, {k.lower(): v for k, v in answer.getheaders()}, answer.read()
    finally:
        connection.close()


def create_event(capacity: int) -> int:
    body = {"nome": "security <img src=x onerror=alert(1)>", "capacidade": capacity}
    return json.loads(send("POST", "/api/eventos", body, port=LOAD_TEST_PORT)[2])["id"]


def buy(event: int, buyer: str = "bot", key: str | None = None):
    headers = {"Idempotency-Key": key or str(uuid4())}
    return send("POST", f"/api/eventos/{event}/compras", {"comprador": buyer}, headers)


def protections_sent_to_the_browser():
    for path in ("/", "/api/saude", "/assets/missing.js"):
        headers = send("GET", path)[1]
        check(f"{path} blocks framing", headers.get("x-frame-options") == "DENY", headers)
        check(f"{path} blocks type guessing", headers.get("x-content-type-options") == "nosniff")
        check(
            f"{path} limits what loads", "default-src" in headers.get("content-security-policy", "")
        )
        check(f"{path} hides the version", headers["server"] == "nginx", headers["server"])


def files_of_the_server():
    page = send("GET", "/")[2]
    for path in ("/.env", "/.git/config", "/nginx.conf", "/api/../nginx.conf"):
        check(f"{path} is only the site", send("GET", path)[2] == page)
    for path in ("/%2e%2e/%2e%2e/etc/passwd", "/assets/../../../etc/passwd"):
        check(f"{path} is refused", send("GET", path)[0] == 400)
    check("metrics are not public", send("GET", "/api/metrics")[0] == 404)


def injections():
    event = create_event(5)
    for name in ("'); DROP TABLE pedidos;--", "${7*7}", "<script>alert(1)</script>"):
        check(f"{name} is just a name", buy(event, name)[0] == 201)
    check("the event is still there", send("GET", f"/api/eventos/{event}")[0] == 200)
    check("null character is refused", buy(event, "a\0b")[0] == 422)
    check("giant body is refused", buy(event, "a" * 2_000_000)[0] == 413)
    status, headers, _ = send("GET", "/api/eventos/", headers={"Host": "evil.test"})
    check("no redirect to another site", status == 404 and "location" not in headers, headers)


def someone_elses_order():
    event, key = create_event(5), str(uuid4())
    order = json.loads(buy(event, "victim", key)[2])
    check("the key of another person is refused", buy(event, "attacker", key)[0] == 422)
    wrong = {"Idempotency-Key": str(uuid4())}
    answer = send("POST", f"/api/pedidos/{order['pedido_id']}/desistir", headers=wrong)
    check("cannot give up for another person", answer[0] == 404)
    public = send("GET", f"/api/pedidos/{order['pedido_id']}")[2].decode()
    check("a public order shows no name or key", "victim" not in public and key not in public)


def floods():
    event = create_event(300)
    with ThreadPoolExecutor(20) as pool:
        bought = [r[0] for r in pool.map(lambda _: buy(event), range(200))]
        created = [
            r[0]
            for r in pool.map(
                lambda _: send("POST", "/api/eventos", {"nome": "security", "capacidade": 1}),
                range(30),
            )
        ]
    check("a script cannot take every ticket", bought.count(201) < 60, bought.count(201))
    check("the rest is told to slow down", set(bought) == {201, 429}, set(bought))
    check("events cannot be created in bulk", created.count(201) <= 6, created.count(201))

    screens = []
    for _ in range(130):
        screen = socket.create_connection((HOST, PORT), 5)
        screen.settimeout(5)
        screen.sendall(f"GET /api/eventos/{event}/ao-vivo HTTP/1.1\r\nHost: x\r\n\r\n".encode())
        screens.append(screen)
    refused = sum(b" 429 " in screen.recv(100) for screen in screens)
    for screen in screens:
        screen.close()
    check("live screens per visitor are limited", refused >= 30, refused)


for attack in (
    protections_sent_to_the_browser,
    files_of_the_server,
    injections,
    someone_elses_order,
    floods,
):
    print(f"\n{attack.__name__.replace('_', ' ')}")
    attack()
print(f"\n{failures} failed" if failures else "\nAll defenses held")
sys.exit(bool(failures))

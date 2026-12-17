import argparse
import json
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit


class CRMHandler(BaseHTTPRequestHandler):
    def respond(self, status, content, content_type="application/json"):
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def reply_json(self, status, content):
        self.respond(status, json.dumps(content, ensure_ascii=False))

    def do_GET(self):
        url = urlsplit(self.path)
        cards = self.server.cards
        if url.path == "/":
            parts = []
            for card in cards.values():
                detail = escape(json.dumps(card, ensure_ascii=False, indent=2))
                title = escape(card["title"])
                parts.append(f"<article><h2>Карточка №{card['card_id']}: {title}</h2><pre>{detail}</pre></article>")
            heading = ("<!doctype html><html lang='ru'><meta charset='utf-8'><title>Эмулятор CRM</title>"
                       "<style>body{font:16px system-ui;max-width:900px;margin:2rem auto;padding:0 1rem}"
                       "article{border:1px solid #bbb;padding:1rem;margin:1rem 0}pre{overflow:auto}</style>"
                       f"<h1>Локальный эмулятор CRM</h1><p>Карточек: {len(cards)}</p>")
            self.respond(200, heading + "".join(parts), "text/html")
            return
        if url.path == "/api/cards":
            value = parse_qs(url.query).get("operation_id", [""])[0]
            if not value.isascii() or not value.isdecimal() or len(value) > 10 or int(value) <= 0:
                self.reply_json(400, {"error": "Нужен положительный operation_id."})
                return
            self.reply_json(200, {"card": cards.get(int(value))})
            return
        self.reply_json(404, {"error": "Маршрут не найден."})

    def do_POST(self):
        if self.path != "/api/cards":
            self.reply_json(404, {"error": "Маршрут не найден."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 1024 * 1024:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if (not isinstance(data, dict) or type(data.get("operation_id")) is not int
                    or data["operation_id"] <= 0 or not isinstance(data.get("title"), str)
                    or not isinstance(data.get("result"), dict)):
                raise ValueError
        except ValueError:
            self.reply_json(400, {"error": "Неверное тело запроса."})
            return
        cards = self.server.cards
        operation_id = data["operation_id"]
        # Отдельная проверка защищает от повторного POST в обход клиента.
        if operation_id in cards:
            self.reply_json(409, {"error": "Карточка уже существует."})
            return
        card = {**data, "card_id": len(cards) + 1}
        cards[operation_id] = card
        self.reply_json(201, {"card": card})


def main():
    parser = argparse.ArgumentParser(description="Учебный локальный эмулятор CRM.")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    # Карточки хранятся до остановки сервера; база ЛР5 не меняется.
    with HTTPServer(("127.0.0.1", args.port), CRMHandler) as server:
        server.cards = {}
        print(f"Локальный эмулятор CRM: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

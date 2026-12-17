import argparse
import json
import logging
from pathlib import Path
from urllib.parse import urlsplit

import requests

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("crm_sync")


def local_api(value):
    url = urlsplit(value)
    if (url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost"}
            or url.username or url.password or url.query or url.fragment
            or url.path.rstrip("/") != "/api"):
        raise ValueError("В config.json ожидается локальный HTTP-адрес /api.")
    return value.rstrip("/")


def request_json(session, method, url, step, expected_status, **options):
    try:
        response = session.request(method, url, timeout=5, allow_redirects=False, **options)
    except requests.RequestException:
        LOG.error("%s: %s, HTTP-ответ не получен", step, method)
        raise ValueError(f"{step}: сервер недоступен или не ответил вовремя.") from None
    if response.status_code != expected_status:
        LOG.error("%s: %s, HTTP %s", step, method, response.status_code)
        raise ValueError(f"{step}: HTTP {response.status_code}.")
    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        LOG.error("%s: %s, HTTP %s, неверный JSON", step, method, response.status_code)
        raise ValueError(f"{step}: сервер вернул неверный JSON.") from None
    LOG.info("%s: %s, HTTP %s", step, method, response.status_code)
    return data


def card_from_operation(operation, operation_id):
    result = operation.get("result")
    if (type(operation.get("id")) is not int or operation["id"] != operation_id
            or not isinstance(operation.get("title"), str)
            or not isinstance(operation.get("created_at"), str)
            or not isinstance(operation.get("input_matrix"), list)
            or not isinstance(result, dict)):
        raise ValueError("Ответ ЛР5 не содержит полей выбранной операции.")
    fields = ("matrix", "min_value", "max_value", "min_row", "max_row")
    if any(field not in result for field in fields):
        raise ValueError("В ответе ЛР5 отсутствуют поля результата.")
    rows = len(operation["input_matrix"])
    # В ответе ЛР5 индексы начинаются с нуля; сохраняем значения без пересчёта.
    if (not rows or not isinstance(result["matrix"], list)
            or any(type(result[name]) is not int or not 0 <= result[name] < rows
                   for name in ("min_row", "max_row"))):
        raise ValueError("В ответе ЛР5 неверны матрица или номера строк.")
    return {"operation_id": operation_id, "title": operation["title"],
            "created_at": operation["created_at"], "input_matrix": operation["input_matrix"],
            "result": {name: result[name] for name in fields}}


def sync_operation(session, operation_id, source_api, crm_api):
    operation = request_json(session, "GET", f"{source_api}/operations/{operation_id}", "Чтение ЛР5", 200)
    payload = card_from_operation(operation, operation_id)
    lookup = request_json(session, "GET", f"{crm_api}/cards", "Поиск карточки", 200,
                          params={"operation_id": operation_id})
    # Создаём запись только после явного ответа CRM, что карточки ещё нет.
    if "card" not in lookup:
        raise ValueError("Поиск CRM: в ответе нет поля card.")
    existing = lookup["card"]
    if existing is not None:
        if not isinstance(existing, dict) or type(existing.get("card_id")) is not int:
            raise ValueError("Поиск CRM: неверная карточка в ответе.")
        if existing.get("operation_id") != operation_id:
            raise ValueError("Поиск CRM: возвращена карточка другой операции.")
        if any(existing.get(key) != value for key, value in payload.items()):
            raise ValueError("Карточка уже есть, но данные операции изменились. Карточка не обновлена.")
        LOG.info("Пропуск дубликата: операция %s, карточка %s", operation_id, existing["card_id"])
        return f"Дубликат: операция #{operation_id} уже в карточке #{existing['card_id']}."
    created = request_json(session, "POST", f"{crm_api}/cards", "Создание карточки", 201, json=payload)
    card = created.get("card")
    if (not isinstance(card, dict) or type(card.get("card_id")) is not int
            or card.get("operation_id") != operation_id):
        raise ValueError("Создание CRM: нет подтверждённого ID карточки. Сначала проверьте поиск.")
    LOG.info("Создана карточка: операция %s, карточка %s", operation_id, card["card_id"])
    return f"Создана карточка #{card['card_id']} для операции #{operation_id}."


def main():
    parser = argparse.ArgumentParser(description="Передача операции ЛР5 в локальный эмулятор CRM.")
    parser.add_argument("--operation-id", type=int, required=True, help="номер операции в истории ЛР5")
    args = parser.parse_args()
    if not 0 < args.operation_id <= 2147483647:
        parser.error("номер операции должен быть целым числом от 1 до 2147483647")
    logging.basicConfig(filename=ROOT / "crm_sync.log", encoding="utf-8", level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s")
    LOG.info("Начат обмен: операция %s", args.operation_id)
    try:
        config = json.loads((ROOT / "config.json").read_text(encoding="utf-8-sig"))
        source_api = local_api(config["source_api_url"])
        crm_api = local_api(config["crm_api_url"])
        with requests.Session() as session:
            # Локальные запросы не направляем через прокси из окружения.
            session.trust_env = False
            print(sync_operation(session, args.operation_id, source_api, crm_api))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        LOG.error("Операция %s: %s", args.operation_id, error)
        print(f"Ошибка: {error}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

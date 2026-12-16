"""Проверка формата запроса.

Выполняется целиком до обращения к хранилищу: невалидный запрос получает 400,
даже если его ключ уже использован успешным запросом.
"""

import json
from dataclasses import dataclass
from typing import Any

MAX_KEY_LENGTH = 255
MAX_QUOTA_ID_LENGTH = 255
# Верхняя граница колонки INTEGER в PostgreSQL. Большие числа отклоняются
# как невалидный запрос, а не падают с ошибкой переполнения в базе.
MAX_QUANTITY = 2_147_483_647

_ALLOWED_FIELDS = {"quota_id", "quantity"}


class InvalidRequest(Exception):
    """Запрос не соответствует контракту (400 invalid_request)."""


@dataclass(frozen=True)
class ReservationRequest:
    idempotency_key: str
    quota_id: str
    quantity: int


def parse_idempotency_key(values: list[str]) -> str:
    """Проверяет заголовок Idempotency-Key.

    Правила для пробелов:
    * пробелы и табуляции по краям не входят в ключ. Их и так отрезает HTTP-сервер
      (RFC 9110, OWS вокруг значения заголовка), strip здесь делает правило
      независимым от сервера;
    * пробелы внутри ключа сохраняются: "a b" и "ab" — разные ключи;
    * ключ, пустой после отрезания пробелов, невалиден.

    Допускаются только печатные ASCII-символы, длина до MAX_KEY_LENGTH.
    """
    if len(values) != 1:
        raise InvalidRequest("Idempotency-Key header must be sent exactly once")
    key = values[0].strip(" \t")
    if not key:
        raise InvalidRequest("Idempotency-Key must be a non-empty string")
    if len(key) > MAX_KEY_LENGTH:
        raise InvalidRequest(f"Idempotency-Key must be at most {MAX_KEY_LENGTH} characters")
    if not all(0x20 <= ord(ch) <= 0x7E for ch in key):
        raise InvalidRequest("Idempotency-Key must contain printable ASCII characters only")
    return key


def _object_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for name, value in pairs:
        if name in result:
            raise InvalidRequest(f"duplicate field {name!r}")
        result[name] = value
    return result


def _reject_constant(name: str) -> Any:
    raise InvalidRequest(f"{name} is not valid JSON")


def parse_body(raw: bytes) -> tuple[str, int]:
    """Разбирает JSON-тело и возвращает (quota_id, quantity).

    Типы проверяются строго, без приведения: "3", 3.0 и true — не целые числа.
    """
    try:
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_object_without_duplicates,
            parse_constant=_reject_constant,
        )
    except InvalidRequest:
        raise
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise InvalidRequest("body must be a valid UTF-8 JSON document") from None

    if not isinstance(data, dict):
        raise InvalidRequest("body must be a JSON object")
    unknown = set(data) - _ALLOWED_FIELDS
    if unknown:
        raise InvalidRequest(f"unknown fields: {', '.join(sorted(unknown))}")
    missing = _ALLOWED_FIELDS - set(data)
    if missing:
        raise InvalidRequest(f"missing fields: {', '.join(sorted(missing))}")

    quota_id = data["quota_id"]
    if type(quota_id) is not str or not quota_id.strip():
        raise InvalidRequest("quota_id must be a non-empty string")
    if len(quota_id) > MAX_QUOTA_ID_LENGTH:
        raise InvalidRequest(f"quota_id must be at most {MAX_QUOTA_ID_LENGTH} characters")

    quantity = data["quantity"]
    # type() вместо isinstance(): bool — подкласс int, а true не является числом.
    if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
        raise InvalidRequest(f"quantity must be an integer from 1 to {MAX_QUANTITY}")

    return quota_id, quantity


def parse_request(key_headers: list[str], raw_body: bytes) -> ReservationRequest:
    key = parse_idempotency_key(key_headers)
    quota_id, quantity = parse_body(raw_body)
    return ReservationRequest(idempotency_key=key, quota_id=quota_id, quantity=quantity)

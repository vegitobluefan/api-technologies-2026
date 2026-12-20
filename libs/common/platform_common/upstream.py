"""Вызов нижестоящего REST-сервиса из Gateway: таймаут, X-Request-Id, перевод сбоев в наши ошибки."""
import asyncio

import httpx

from .errors import ApiError

_UPSTREAM_ERRORS = {
    400: "INVALID_REQUEST",
    404: "COMPANY_NOT_FOUND",
    503: "SERVICE_UNAVAILABLE",
    504: "UPSTREAM_TIMEOUT",
}


async def get_json(client: httpx.AsyncClient, url: str, request_id: str,
                   params: dict | None = None, timeout: float = 0.9):
    try:
        # HTTPX ограничивает ожидание каждого фрагмента отдельно. Gateway нужен общий бюджет.
        async with asyncio.timeout(timeout):
            r = await client.get(url, params=params, headers={"X-Request-Id": request_id}, timeout=timeout)
    except (TimeoutError, httpx.TimeoutException):
        raise ApiError(504, "UPSTREAM_TIMEOUT", "Нижестоящий сервис не ответил вовремя") from None
    except httpx.HTTPError:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Нижестоящий сервис недоступен") from None

    try:
        body = r.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Нижестоящий сервис вернул некорректный JSON")
    if r.status_code == 200:
        return body, r.headers.get("X-Cache")

    code = _UPSTREAM_ERRORS.get(r.status_code)
    if code and body.get("code") == code and isinstance(body.get("message"), str):
        details = body.get("details") if r.status_code == 400 else None
        if not isinstance(details, list) or not all(
            isinstance(item, dict) and isinstance(item.get("field"), str)
            and isinstance(item.get("problem"), str) for item in details
        ):
            details = None
        raise ApiError(r.status_code, code, body["message"], details)
    raise ApiError(503, "SERVICE_UNAVAILABLE", f"Нижестоящий сервис вернул {r.status_code}")

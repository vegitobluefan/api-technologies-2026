"""Проверка границы Gateway и внутренних REST-сервисов без сетевых вызовов."""
import asyncio
import unittest

import httpx

from platform_common.errors import ApiError
from platform_common.upstream import get_json


class UpstreamTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, handler, timeout=0.9):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await get_json(client, "http://service/company", "trace-test", timeout=timeout)

    async def test_deadline_covers_whole_request(self):
        async def slow_response(request):
            await asyncio.sleep(0.2)
            return httpx.Response(200, json={"status": "ok"})

        with self.assertRaises(ApiError) as error:
            await self.request(slow_response, timeout=0.02)
        self.assertEqual((error.exception.status, error.exception.code), (504, "UPSTREAM_TIMEOUT"))

    async def test_transport_failures(self):
        for exc, status, code in (
            (httpx.ConnectError("offline"), 503, "SERVICE_UNAVAILABLE"),
            (httpx.ReadTimeout("timeout"), 504, "UPSTREAM_TIMEOUT"),
        ):
            def unavailable(request):
                raise exc

            with self.subTest(status=status), self.assertRaises(ApiError) as error:
                await self.request(unavailable)
            self.assertEqual((error.exception.status, error.exception.code), (status, code))

    async def test_unexpected_responses_become_unavailable(self):
        for response in (
            httpx.Response(200, text="not JSON"),
            httpx.Response(200, json=[]),
            httpx.Response(404, json={"code": "INVALID_REQUEST", "message": "unknown route"}),
            httpx.Response(500, json={"code": "INTERNAL_ERROR", "message": "internal details"}),
            httpx.Response(429, json={"code": "RATE_LIMIT", "message": "wait"}),
        ):
            with self.subTest(response=response), self.assertRaises(ApiError) as error:
                await self.request(lambda request: response)
            self.assertEqual((error.exception.status, error.exception.code), (503, "SERVICE_UNAVAILABLE"))

    async def test_validation_error_preserves_field_details(self):
        details = [{"field": "inn", "problem": "invalid"}]

        def invalid(request):
            self.assertEqual(request.headers["X-Request-Id"], "trace-test")
            return httpx.Response(400, json={"code": "INVALID_REQUEST", "message": "bad", "details": details})

        with self.assertRaises(ApiError) as error:
            await self.request(invalid)
        self.assertEqual((error.exception.status, error.exception.details), (400, details))

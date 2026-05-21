"""Tests for API middleware."""

import pytest
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.testclient import TestClient
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.middleware import Middleware

from src.api.middleware import (
    AuthMiddleware,
    RateLimitMiddleware,
    LoggingMiddleware,
    ErrorSanitizationMiddleware,
    sanitize_exception,
    SENSITIVE_KEYS,
    SECURITY_HEADERS,
)


class TestSanitizeException:
    def test_returns_error_type_and_message(self):
        exc = ValueError("bad input")
        result = sanitize_exception(exc)
        assert result["error"] == "ValueError"
        assert result["message"] == "bad input"
        assert "stack" not in result
        assert "traceback" not in result

    def test_masks_sensitive_key_in_message(self):
        exc = RuntimeError("password=secret123 failed")
        result = sanitize_exception(exc)
        assert "[sensitive details redacted]" in result["message"]
        assert "secret123" not in result["message"]

    def test_masks_api_key_in_message(self):
        exc = KeyError("api_key=sk-abc123")
        result = sanitize_exception(exc)
        assert "[sensitive details redacted]" in result["message"]
        assert "sk-abc123" not in result["message"]

    def test_allows_generic_messages(self):
        exc = TypeError("expected int, got str")
        result = sanitize_exception(exc)
        assert result["message"] == "expected int, got str"


class TestErrorSanitizationMiddleware:
    @pytest.fixture
    def client(self):
        async def raise_sensitive(request):
            raise RuntimeError("Token abc-secret-token is invalid")

        async def raise_generic(request):
            raise ValueError("missing field")

        async def ok_handler(request):
            return JSONResponse({"status": "ok"})

        app = Starlette(
            routes=[
                Route("/ok", ok_handler, methods=["GET"]),
                Route("/sensitive", raise_sensitive, methods=["GET"]),
                Route("/generic", raise_generic, methods=["GET"]),
            ],
            middleware=[
                Middleware(ErrorSanitizationMiddleware),
            ],
        )
        return TestClient(app)

    def test_returns_500_for_exception(self, client):
        response = client.get("/generic")
        assert response.status_code == 500
        body = response.json()
        assert body["error"] == "ValueError"
        assert body["message"] == "missing field"

    def test_redacts_sensitive_exception(self, client):
        response = client.get("/sensitive")
        assert response.status_code == 500
        body = response.json()
        assert body["error"] == "RuntimeError"
        assert "[sensitive details redacted]" in body["message"]
        assert "abc-secret-token" not in body["message"]
        assert "token" not in body["message"].lower()

    def test_no_stack_trace_in_response(self, client):
        response = client.get("/generic")
        body = response.json()
        assert "traceback" not in body
        assert "stack" not in body
        assert "File \"" not in str(body)

    def test_successful_request_unaffected(self, client):
        response = client.get("/ok")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_response_is_json(self, client):
        response = client.get("/generic")
        assert response.headers["content-type"] == "application/json"

    def test_security_headers_on_error(self, client):
        response = client.get("/generic")
        for header, value in SECURITY_HEADERS.items():
            assert response.headers[header] == value, f"Missing or incorrect {header}"

    def test_no_stack_trace_and_has_security_headers(self, client):
        response = client.get("/sensitive")
        assert response.status_code == 500
        assert "X-Content-Type-Options" in response.headers
        assert "X-Frame-Options" in response.headers
        assert "Content-Security-Policy" in response.headers

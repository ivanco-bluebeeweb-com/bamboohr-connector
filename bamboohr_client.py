"""BambooHR HTTP client: BYOK Basic authentication and safe error mapping."""
from __future__ import annotations

import base64
import re

BASE_SUFFIX = ".bamboohr.com"
ACCOUNT_MISSING = "BAMBOOHR_ACCOUNT_MISSING"
CREDENTIALS_REJECTED = "BAMBOOHR_CREDENTIALS_REJECTED"
NOT_FOUND = "BAMBOOHR_NOT_FOUND"
VALIDATION_FAILED = "BAMBOOHR_VALIDATION_FAILED"
RATE_LIMITED = "BAMBOOHR_RATE_LIMITED"
BACKEND_ERROR = "BAMBOOHR_BACKEND_ERROR"
UNEXPECTED_RESPONSE = "BAMBOOHR_UNEXPECTED_RESPONSE"

_MESSAGES = {
    ACCOUNT_MISSING: "No BambooHR company is connected yet. Use connect_bamboohr first.",
    CREDENTIALS_REJECTED: "BambooHR rejected this API key for the specified company subdomain.",
    NOT_FOUND: "BambooHR did not find that resource, or your API key cannot access it.",
    VALIDATION_FAILED: "BambooHR rejected the supplied data.",
    RATE_LIMITED: "BambooHR rate limit reached. Try again shortly.",
    BACKEND_ERROR: "BambooHR had a server error while processing this request. Try again shortly.",
    UNEXPECTED_RESPONSE: "BambooHR returned a response the connector could not safely interpret.",
}


class ClientFail(Exception):
    def __init__(self, code: str, detail: str = "", retryable: bool = False):
        self.code = code
        self.detail = detail
        self.retryable = retryable
        message = _MESSAGES.get(code, code)
        super().__init__(f"{message} {detail}".strip())


def normalize_subdomain(value: str) -> str:
    candidate = (value or "").strip().lower()
    candidate = re.sub(r"^https?://", "", candidate).split("/")[0]
    candidate = candidate.removesuffix(".bamboohr.com")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", candidate):
        raise ValueError("Use only your BambooHR company subdomain, e.g. 'acme'.")
    return candidate


def base_url(subdomain: str) -> str:
    """Return the tenant host; callers use exact versioned OpenAPI paths."""
    return f"https://{normalize_subdomain(subdomain)}{BASE_SUFFIX}"


def _headers(api_key: str) -> dict[str, str]:
    token = base64.b64encode(f"{api_key}:x".encode()).decode()
    return {"Authorization": f"Basic {token}", "Accept": "application/json"}


def _response_body(resp):
    return resp.body if isinstance(resp.body, (dict, list)) else {}


def _raise_for_status(resp, action: str) -> dict | list:
    if 200 <= resp.status_code < 300:
        return _response_body(resp)
    if resp.status_code in (401, 403):
        raise ClientFail(CREDENTIALS_REJECTED)
    if resp.status_code == 404:
        raise ClientFail(NOT_FOUND)
    if resp.status_code in (400, 409, 422):
        body = _response_body(resp)
        detail = str(body.get("message") or body.get("error") or "") if isinstance(body, dict) else ""
        raise ClientFail(VALIDATION_FAILED, detail)
    if resp.status_code == 429:
        raise ClientFail(RATE_LIMITED, retryable=True)
    if resp.status_code >= 500:
        raise ClientFail(BACKEND_ERROR, retryable=True)
    raise ClientFail(UNEXPECTED_RESPONSE, f"HTTP {resp.status_code} while {action}")


async def request(ctx, method: str, subdomain: str, api_key: str, path: str, *, params: dict | None = None, json: dict | None = None, action: str = "request"):
    fn = getattr(ctx.http, method)
    kwargs: dict = {"headers": _headers(api_key)}
    if params:
        kwargs["params"] = {key: value for key, value in params.items() if value not in (None, "", [], {})}
    if json is not None:
        kwargs["json"] = json
        kwargs["headers"] = {**kwargs["headers"], "Content-Type": "application/json"}
    response = await fn(f"{base_url(subdomain)}{path}", **kwargs)
    return _raise_for_status(response, action)


async def probe(ctx, subdomain: str, api_key: str) -> None:
    """Minimal safe request used only to validate a new connection."""
    await request(ctx, "get", subdomain, api_key, "/api/v1/meta/fields", action="verifying connection")

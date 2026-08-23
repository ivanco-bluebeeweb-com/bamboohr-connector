"""BambooHR Connector extension declaration and secret configuration.

BambooHR API access belongs to the customer's own HRIS tenant. Imperal uses a
BYOK connection: the company subdomain and API key are stored only in the
secret vault and sent directly to BambooHR via HTTP Basic authentication.
"""
from __future__ import annotations

import json

from imperal_sdk import ChatExtension, Extension

ext = Extension(
    "bamboohr-connector",
    version="0.1.0",
    display_name="BambooHR",
    description=(
        "Connect your own BambooHR company to manage permitted employee data, "
        "custom tables, Time Off, reports, datasets, company files and webhooks, "
        "plus read-only workforce and leave-operation insights. BambooHR remains "
        "the system of record and its API-key permissions always apply."
    ),
    icon="icon.svg",
    capabilities=["bamboohr:read", "bamboohr:write"],
    actions_explicit=True,
    system=False,
)

chat = ChatExtension(
    ext,
    tool_name="bamboohr",
    description=(
        "BambooHR Connector for employee records, employee field metadata and "
        "custom tables, Time Off requests/balances/history, reports/datasets, "
        "company files and webhooks, with safe read-only workforce insights."
    ),
)

ext.secret(
    "bamboohr_connections",
    "JSON list of BambooHR connections managed by connect_bamboohr. Contains each company subdomain and API key; never expose it.",
    required=True,
    write_mode="both",
    max_bytes=65536,
    rotation_hint_days=180,
)(lambda: None)


@ext.health_check
async def health_check(ctx) -> dict:
    """Reports local connection configuration without contacting BambooHR."""
    raw = await ctx.secrets.get("bamboohr_connections")
    try:
        count = len(json.loads(raw)) if raw else 0
    except (TypeError, ValueError):
        count = 0
    return {
        "healthy": True,
        "detail": f"{count} BambooHR company connection(s) configured." if count else "Not connected yet — run connect_bamboohr.",
    }

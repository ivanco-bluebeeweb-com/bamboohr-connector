"""Complete official BambooHR OpenAPI catalogue and constrained API executor.

The catalogue is generated from BambooHR's public OpenAPI document. The generic
executor deliberately accepts only a documented method/path pair; it cannot be
used as an arbitrary URL fetcher or to send the saved API key elsewhere.
"""
from __future__ import annotations

import re

import bamboohr_client as bc
from app import chat
from bamboohr_operations import OPERATION_BY_ID, OPERATIONS
from handlers import _call, _connected, _list, _record
from imperal_sdk import ActionResult
from schemas import GenericRecord, GenericRecordList, PublicOperationListParams, PublicOperationParams


def _error(exc: bc.ClientFail) -> ActionResult:
    return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


def _expand_path(template: str, values: dict[str, str]) -> str:
    needed = set(re.findall(r"\{([^}]+)\}", template))
    missing = sorted(key for key in needed if not str(values.get(key, "")).strip())
    if missing:
        raise ValueError("Missing path parameter(s): " + ", ".join(missing))
    path = template
    for key in needed:
        value = str(values[key]).strip()
        if "/" in value or "?" in value or "#" in value:
            raise ValueError(f"Invalid value for path parameter '{key}'.")
        path = path.replace("{" + key + "}", value)
    return path


@chat.function(
    "list_public_api_operations",
    "List BambooHR's full official public OpenAPI operation catalogue. Use query to find operations for onboarding, scheduling, time tracking, benefits, compensation, goals, applicants, files or any other supported domain.",
    action_type="read", chain_callable=True, data_model=GenericRecordList,
    event="bamboohr-connector.list_public_api_operations",
)
async def list_public_api_operations(ctx, params: PublicOperationListParams) -> ActionResult:
    """Return official API operations without making a provider request."""
    needle = params.query.strip().lower()
    matches = [
        operation for operation in OPERATIONS
        if not needle or needle in (operation["path"] + " " + operation["summary"] + " " + operation["id"]).lower()
    ][:params.limit]
    rows = [
        GenericRecord(
            id=operation["id"],
            title=f"{operation['method']} {operation['path']}",
            data={"method": operation["method"], "path": operation["path"], "summary": operation["summary"]},
        )
        for operation in matches
    ]
    return ActionResult.success(
        GenericRecordList(rows=rows, total=len(matches), warning="Catalogue is generated from BambooHR's public OpenAPI document fetched 2026-08-23."),
        f"Found {len(rows)} official BambooHR operation(s).",
    )


@chat.function(
    "call_public_api_operation",
    "Call one exact BambooHR operation from list_public_api_operations. The connector accepts only official OpenAPI paths; BambooHR permissions still govern access. Use only with a reviewed payload for write or destructive operations.",
    action_type="destructive", chain_callable=True, data_model=GenericRecord,
    effects=["bamboohr.provider.modified"],
    event="bamboohr-connector.call_public_api_operation",
)
async def call_public_api_operation(ctx, params: PublicOperationParams) -> ActionResult:
    """Execute one provider-documented operation through the strict allowlist."""
    operation = OPERATION_BY_ID.get(params.operation_id)
    if operation is None:
        return ActionResult.error("Unknown operation_id. Use list_public_api_operations to select an official BambooHR operation.", code="BAMBOOHR_OPERATION_UNKNOWN")
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    try:
        path = _expand_path(operation["path"], params.path_params)
        method = operation["method"].lower()
        body = await _call(
            ctx, conn, method, path,
            params=params.query or None,
            json_body=params.payload or None,
            action=f"calling official BambooHR operation {operation['method']} {operation['path']}",
        )
        result = _list(body) if isinstance(body, list) else _record(body, params.operation_id)
        return ActionResult.success(result, f"BambooHR completed {operation['method']} {operation['path']}.")
    except ValueError as exc:
        return ActionResult.error(str(exc), code="BAMBOOHR_OPERATION_INPUT_INVALID")
    except bc.ClientFail as exc:
        return _error(exc)

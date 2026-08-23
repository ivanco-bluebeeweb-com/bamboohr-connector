"""BambooHR chat tools: HRIS records, Time Off, reporting and webhooks."""
from __future__ import annotations

import json
import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta
from typing import Any

import bamboohr_client as bc
from app import chat
from imperal_sdk import ActionResult
from schemas import (
    AdjustTimeOffBalanceParams, AuditParams, CompanyFileParams, ConnectBambooHRParams,
    ConnectionList, CreateEmployeeParams, CreateTableRowParams, CreateTimeOffRequestParams,
    DataGapsParams, DeleteResult, DisconnectBambooHRParams, EmployeeIdParams,
    EmployeeListParams, FieldOptionsParams, GenericRecord, GenericRecordList,
    ListFieldsParams, NoParams, ProviderConnection, ReportParams, TableRowParams,
    TableRowsParams, TimeOffEmployeeParams, TimeOffRequestActionParams,
    UpdateEmployeeParams, UpdateTableRowParams, WebhookCreateParams, WebhookIdParams,
    WorkforceSnapshotParams,
)

_SECRET = "bamboohr_connections"


async def _load(ctx) -> list[dict]:
    raw = await ctx.secrets.get(_SECRET)
    try:
        data = json.loads(raw) if raw else []
    except (TypeError, ValueError):
        data = []
    return data if isinstance(data, list) else []


async def _save(ctx, rows: list[dict]) -> None:
    await ctx.secrets.set(_SECRET, json.dumps(rows))


async def _connection(ctx, connection_id: str = "") -> dict | None:
    rows = await _load(ctx)
    if connection_id:
        return next((row for row in rows if row.get("id") == connection_id), None)
    return rows[0] if rows else None


async def _connected(ctx, connection_id: str = ""):
    conn = await _connection(ctx, connection_id)
    if conn is None:
        return None, ActionResult.error("No BambooHR company is connected yet. Use connect_bamboohr first.", code=bc.ACCOUNT_MISSING)
    return conn, None


def _conn_entity(conn: dict) -> ProviderConnection:
    subdomain = conn.get("subdomain", "")
    return ProviderConnection(
        id=conn.get("id", ""), title=conn.get("label") or f"{subdomain}.bamboohr.com",
        connected=True, detail=f"BambooHR company: {subdomain}.bamboohr.com", subdomain=subdomain,
    )


def _record(item: Any, fallback_id: str = "") -> GenericRecord:
    body = item if isinstance(item, dict) else {"value": item}
    record_id = str(body.get("employeeId") or body.get("id") or body.get("requestId") or body.get("webhookId") or fallback_id)
    title = str(body.get("displayName") or body.get("name") or body.get("firstName") or body.get("title") or record_id)
    restricted = body.get("_restrictedFields") or []
    return GenericRecord(id=record_id, title=title, restricted_fields=restricted if isinstance(restricted, list) else [], data=body)


def _list(body: Any) -> GenericRecordList:
    if isinstance(body, list):
        rows, meta, links = body, {}, {}
    elif isinstance(body, dict):
        rows = body.get("data") or body.get("employees") or body.get("results") or body.get("webhooks") or body.get("files") or []
        meta, links = body.get("meta") or {}, body.get("_links") or {}
    else:
        rows, meta, links = [], {}, {}
    if not isinstance(rows, list):
        rows = []
    next_link = links.get("next", "") if isinstance(links, dict) else ""
    total = meta.get("total", len(rows)) if isinstance(meta, dict) else len(rows)
    return GenericRecordList(rows=[_record(row) for row in rows], total=int(total or 0), next_cursor=str(next_link or ""))


async def _call(ctx, conn: dict, method: str, path: str, *, params: dict | None = None, json_body: dict | None = None, action: str = "request"):
    return await bc.request(ctx, method, conn["subdomain"], conn["api_key"], path, params=params, json=json_body, action=action)


@chat.function("connect_bamboohr", "Connect a BambooHR company by saving its company subdomain and API key after verifying them. The API key is stored as a secret and never returned.", action_type="write", chain_callable=True, data_model=ProviderConnection, event="bamboohr-connector.connect_bamboohr", effects=["bamboohr.provider.connected"])
async def connect_bamboohr(ctx, params: ConnectBambooHRParams) -> ActionResult:
    """Registered BambooHR connector action."""
    try:
        subdomain = bc.normalize_subdomain(params.subdomain)
        await bc.probe(ctx, subdomain, params.api_key)
    except ValueError as exc:
        return ActionResult.error(str(exc), code="BAMBOOHR_INVALID_SUBDOMAIN")
    except bc.ClientFail as exc:
        return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)
    rows = await _load(ctx)
    entry = {"id": str(uuid.uuid4()), "subdomain": subdomain, "api_key": params.api_key, "label": params.label}
    rows.append(entry)
    await _save(ctx, rows)
    return ActionResult.success(_conn_entity(entry), f"Connected {subdomain}.bamboohr.com.", refresh_panels=["bamboohr_main", "bamboohr_settings"])


@chat.function("disconnect_bamboohr", "Disconnect a BambooHR company by deleting its saved subdomain and API key. Nothing is changed in BambooHR.", action_type="write", chain_callable=True, data_model=DeleteResult, event="bamboohr-connector.disconnect_bamboohr", effects=["bamboohr.provider.disconnected"])
async def disconnect_bamboohr(ctx, params: DisconnectBambooHRParams) -> ActionResult:
    """Registered BambooHR connector action."""
    rows = await _load(ctx)
    remaining = [row for row in rows if row.get("id") != params.connection_id]
    if len(remaining) == len(rows):
        return ActionResult.error("No BambooHR connection has that id.", code="BAMBOOHR_CONNECTION_NOT_FOUND")
    await _save(ctx, remaining)
    return ActionResult.success(DeleteResult(deleted=True, id=params.connection_id), "Disconnected BambooHR company.", refresh_panels=["bamboohr_main", "bamboohr_settings"])


@chat.function("list_connections", "List BambooHR companies connected to this app. API keys are never shown.", action_type="read", chain_callable=True, data_model=ConnectionList, event="bamboohr-connector.list_connections")
async def list_connections(ctx, params: NoParams) -> ActionResult:
    """Registered BambooHR connector action."""
    rows = await _load(ctx)
    return ActionResult.success(ConnectionList(connections=[_conn_entity(row) for row in rows]), f"{len(rows)} BambooHR connection(s).")


@chat.function("list_employees", "List BambooHR employees with cursor pagination. Fields restricted by BambooHR are marked on each returned row.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_employees")
async def list_employees(ctx, params: EmployeeListParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err: return err
    query = {"fields": ",".join(params.fields), "cursor": params.cursor, "limit": params.limit, "status": params.status}
    try:
        result = _list(await _call(ctx, conn, "get", "/api/v1/employees", params=query, action="listing employees"))
        if any(row.restricted_fields for row in result.rows):
            result.warning = "Some requested fields are restricted by BambooHR permissions and were returned as null."
        return ActionResult.success(result, f"Returned {len(result.rows)} employee(s).")
    except bc.ClientFail as exc: return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


@chat.function("get_employee", "Read one BambooHR employee by internal employeeId. employeeId is not the editable Employee #.", action_type="read", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.get_employee")
async def get_employee(ctx, params: EmployeeIdParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err: return err
    try:
        body = await _call(ctx, conn, "get", f"/api/v1/employees/{params.employee_id}", params={"fields": ",".join(params.fields)}, action="reading employee")
        return ActionResult.success(_record(body, params.employee_id), "Employee loaded.")
    except bc.ClientFail as exc: return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


@chat.function("create_employee", "Create a BambooHR employee. Provide only exact BambooHR field names in fields; this does not perform any employment decision.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.create_employee", effects=["bamboohr.employee.created"])
async def create_employee(ctx, params: CreateEmployeeParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err: return err
    payload = {"firstName": params.first_name, "lastName": params.last_name, **params.fields}
    try:
        return ActionResult.success(_record(await _call(ctx, conn, "post", "/api/v1/employees", json_body=payload, action="creating employee")), "Employee created.", refresh_panels=["bamboohr_main"])
    except bc.ClientFail as exc: return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


@chat.function("update_employee", "Update only explicitly supplied BambooHR employee fields. Does not offboard, terminate or make an employment decision.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.update_employee", effects=["bamboohr.employee.updated"])
async def update_employee(ctx, params: UpdateEmployeeParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err: return err
    if not params.fields: return ActionResult.error("Provide at least one field to update.", code="BAMBOOHR_EMPTY_UPDATE")
    try:
        body = await _call(ctx, conn, "post", f"/api/v1/employees/{params.employee_id}", json_body=params.fields, action="updating employee")
        return ActionResult.success(_record(body, params.employee_id), "Employee updated.", refresh_panels=["bamboohr_main"])
    except bc.ClientFail as exc: return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


@chat.function("list_fields", "List BambooHR employee field metadata, including custom fields and tables, before using field names in an employee update or report.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_fields")
async def list_fields(ctx, params: ListFieldsParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err: return err
    try:
        return ActionResult.success(_list(await _call(ctx, conn, "get", "/api/v1/meta/fields", action="listing fields")), "BambooHR fields loaded.")
    except bc.ClientFail as exc: return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


@chat.function("get_field_options", "List selectable options for one BambooHR field, using its field id from list_fields.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.get_field_options")
async def get_field_options(ctx, params: FieldOptionsParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err: return err
    try:
        return ActionResult.success(_list(await _call(ctx, conn, "post", f"/api/v1/datasets/employees/field-options", json_body={"fields": [params.field_id]}, action="reading field options")), "Field options loaded.")
    except bc.ClientFail as exc: return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


async def _table(ctx, params, method: str, suffix: str = "", payload: dict | None = None):
    conn, err = await _connected(ctx, params.connection_id)
    if err: return err
    try:
        path = f"/api/v1/employees/{params.employee_id}/tables/{params.table}{suffix}"
        body = await _call(ctx, conn, method, path, json_body=payload, action="managing employee table")
        if method == "delete": return ActionResult.success(DeleteResult(deleted=True, id=params.row_id), "Custom-table row deleted.")
        return ActionResult.success(_list(body) if method == "get" and not suffix else _record(body, getattr(params, "row_id", "")), "Custom-table operation completed.")
    except bc.ClientFail as exc: return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


@chat.function("list_employee_table_rows", "List all rows in one BambooHR employee custom table.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_employee_table_rows")
async def list_employee_table_rows(ctx, params: TableRowsParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _table(ctx, params, "get")


@chat.function("get_employee_table_row", "Read one BambooHR employee custom-table row.", action_type="read", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.get_employee_table_row")
async def get_employee_table_row(ctx, params: TableRowParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _table(ctx, params, "get", f"/{params.row_id}")


@chat.function("create_employee_table_row", "Create one row in a BambooHR employee custom table using exact table field names.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.create_employee_table_row", effects=["bamboohr.employee_table_row.created"])
async def create_employee_table_row(ctx, params: CreateTableRowParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _table(ctx, params, "post", payload=params.fields)


@chat.function("update_employee_table_row", "Update only explicitly supplied fields on a BambooHR employee custom-table row.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.update_employee_table_row", effects=["bamboohr.employee_table_row.updated"])
async def update_employee_table_row(ctx, params: UpdateTableRowParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _table(ctx, params, "post", f"/{params.row_id}", params.fields)


@chat.function("delete_employee_table_row", "Permanently delete one BambooHR employee custom-table row. This cannot be undone through the connector.", action_type="destructive", chain_callable=True, data_model=DeleteResult, event="bamboohr-connector.delete_employee_table_row", effects=["bamboohr.employee_table_row.deleted"])
async def delete_employee_table_row(ctx, params: TableRowParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _table(ctx, params, "delete", f"/{params.row_id}")

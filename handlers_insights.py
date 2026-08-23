"""BambooHR Dataset v2 and transparent, read-only Imperal HR insights."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

import bamboohr_client as bc
from app import chat
from imperal_sdk import ActionResult
from handlers import _call, _connected, _list, _record
from schemas import AuditParams, DataGapsParams, DatasetParams, GenericRecord, GenericRecordList, WorkforceSnapshotParams


def _error(exc: bc.ClientFail) -> ActionResult:
    return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


async def _employees(ctx, connection_id: str, fields: list[str]) -> tuple[dict | None, ActionResult | None, list[dict]]:
    conn, err = await _connected(ctx, connection_id)
    if err:
        return None, err, []
    try:
        body = await _call(ctx, conn, "get", "/api/v1/employees", params={"fields": ",".join(fields), "limit": 100}, action="loading employees for read-only insight")
    except bc.ClientFail as exc:
        return None, _error(exc), []
    rows = body.get("data", []) if isinstance(body, dict) else body
    return conn, None, rows if isinstance(rows, list) else []


@chat.function("get_dataset_data", "Read a BambooHR Dataset v2 with explicit fields, filter, sorting and cursor. Dataset field permissions remain enforced by BambooHR.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.get_dataset_data")
async def get_dataset_data(ctx, params: DatasetParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    query = {"fields": ",".join(params.fields), "filter": params.filter, "orderBy": params.order_by, "cursor": params.cursor, "limit": params.limit}
    try:
        result = _list(await _call(ctx, conn, "post", f"/api/v2/datasets/{params.dataset}/data", json_body=query, action="reading Dataset v2"))
        if any(row.restricted_fields for row in result.rows):
            result.warning = "Some dataset fields were restricted by BambooHR permissions."
        return ActionResult.success(result, f"Returned {len(result.rows)} Dataset v2 row(s).")
    except bc.ClientFail as exc:
        return _error(exc)


@chat.function("get_workforce_snapshot", "Value-add: summarise the employee roster by permitted department, location and status fields. No HR decision is made and restricted values are excluded from counts.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.get_workforce_snapshot")
async def get_workforce_snapshot(ctx, params: WorkforceSnapshotParams) -> ActionResult:
    """Registered BambooHR connector action."""
    fields = list(dict.fromkeys([field for field in params.group_by if field]))
    _, err, employees = await _employees(ctx, params.connection_id, fields)
    if err:
        return err
    rows: list[GenericRecord] = []
    for field in fields:
        counts = Counter(str(employee.get(field) or "Not set") for employee in employees)
        rows.append(GenericRecord(id=field, title=field, data={"field": field, "counts": dict(counts), "employee_count": len(employees)}))
    return ActionResult.success(GenericRecordList(rows=rows, total=len(rows)), f"Workforce snapshot created from {len(employees)} accessible employee(s).")


@chat.function("find_employee_data_gaps", "Value-add: identify accessible employee records missing explicitly named non-sensitive fields. This is a data-quality queue, never an employment assessment.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.find_employee_data_gaps")
async def find_employee_data_gaps(ctx, params: DataGapsParams) -> ActionResult:
    """Registered BambooHR connector action."""
    fields = list(dict.fromkeys(params.fields))
    _, err, employees = await _employees(ctx, params.connection_id, fields)
    if err:
        return err
    rows: list[GenericRecord] = []
    restricted_seen = False
    for employee in employees:
        restricted = employee.get("_restrictedFields") or []
        missing = [field for field in fields if not employee.get(field) and field not in restricted]
        restricted_seen = restricted_seen or bool(restricted)
        if missing:
            row = _record(employee)
            row.data = {"employee": employee, "missing_fields": missing}
            rows.append(row)
        if len(rows) >= params.limit:
            break
    warning = "Restricted fields were excluded; this is not a complete data-quality result." if restricted_seen else ""
    return ActionResult.success(GenericRecordList(rows=rows, total=len(rows), warning=warning), f"Found {len(rows)} accessible employee record(s) with requested data gaps.")


@chat.function("audit_hr_operations", "Value-add: inspect the visible Time Off request queue for pending requests older than a threshold. It is a review queue, not an automatic approval or denial.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.audit_hr_operations")
async def audit_hr_operations(ctx, params: AuditParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    try:
        body = await _call(ctx, conn, "get", "/time_off/requests", params={"status": "pending"}, action="auditing Time Off queue")
    except bc.ClientFail as exc:
        return _error(exc)
    requests = body.get("data", body) if isinstance(body, dict) else body
    requests = requests if isinstance(requests, list) else []
    cutoff = date.today() - timedelta(days=params.days_pending)
    stale: list[GenericRecord] = []
    for request in requests:
        raw = str(request.get("createdAt") or request.get("created") or "")[:10]
        try:
            is_stale = date.fromisoformat(raw) <= cutoff
        except ValueError:
            is_stale = False
        if is_stale:
            record = _record(request)
            record.data = {"request": request, "finding": f"Pending for at least {params.days_pending} days"}
            stale.append(record)
    return ActionResult.success(GenericRecordList(rows=stale, total=len(stale)), f"Found {len(stale)} visible pending Time Off request(s) older than {params.days_pending} day(s).")

"""BambooHR Time Off, reports, company files, webhooks and insight tools."""
from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

import bamboohr_client as bc
from app import chat
from imperal_sdk import ActionResult
from handlers import _call, _connected, _list, _record
from schemas import (
    AdjustTimeOffBalanceParams, AuditParams, CompanyFileParams, DataGapsParams,
    EmployeeListParams, GenericRecord, GenericRecordList, NoParams, ReportParams,
    TimeOffEmployeeParams, TimeOffRequestActionParams, TimeOffRequestListParams,
    CreateTimeOffRequestParams, WebhookCreateParams, WebhookIdParams,
    WorkforceSnapshotParams,
)


def _error(exc: bc.ClientFail) -> ActionResult:
    return ActionResult.error(str(exc), retryable=exc.retryable, code=exc.code)


async def _timeoff_read(ctx, connection_id: str, path: str, *, params: dict | None = None, label: str = "Time Off data") -> ActionResult:
    conn, err = await _connected(ctx, connection_id)
    if err:
        return err
    try:
        return ActionResult.success(_list(await _call(ctx, conn, "get", path, params=params, action=label)), f"{label} loaded.")
    except bc.ClientFail as exc:
        return _error(exc)


@chat.function("list_time_off_types", "List Time Off types configured in the connected BambooHR company.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_time_off_types")
async def list_time_off_types(ctx, params: NoParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, "", "/api/v1/meta/time_off/types", label="Time Off types")


@chat.function("list_time_off_requests", "List BambooHR Time Off requests, optionally filtered by date range or request status.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_time_off_requests")
async def list_time_off_requests(ctx, params: TimeOffRequestListParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, params.connection_id, "/api/v1/time_off/requests", params={"start": params.start, "end": params.end, "status": params.status}, label="Time Off requests")


@chat.function("get_time_off_balance", "Read all Time Off balances for one BambooHR employee.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.get_time_off_balance")
async def get_time_off_balance(ctx, params: TimeOffEmployeeParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, params.connection_id, f"/api/v1/employees/{params.employee_id}/time_off/calculator", label="Time Off balances")


@chat.function("list_time_off_history", "Read Time Off history for one employee: the balance-affecting ledger, not merely pending requests.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_time_off_history")
async def list_time_off_history(ctx, params: TimeOffEmployeeParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return ActionResult.error("BambooHR's current public API exposes creating Time Off history but not a per-employee history-list endpoint. Use get_time_off_balance and list_time_off_requests for the supported read view.", code="BAMBOOHR_ENDPOINT_UNAVAILABLE")


@chat.function("create_time_off_request", "Create a BambooHR Time Off request. BambooHR permissions and workflow decide whether it becomes approved.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.create_time_off_request", effects=["bamboohr.time_off_request.created"])
async def create_time_off_request(ctx, params: CreateTimeOffRequestParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    payload = {"employeeId": params.employee_id, "timeOffTypeId": params.time_off_type_id, "start": params.start, "end": params.end, "amount": params.amount, "notes": params.notes}
    try:
        body = await _call(ctx, conn, "put", f"/api/v1/employees/{params.employee_id}/time_off/request", json_body=payload, action="creating Time Off request")
        return ActionResult.success(_record(body), "Time Off request created.")
    except bc.ClientFail as exc:
        return _error(exc)


async def _request_action(ctx, params: TimeOffRequestActionParams, action: str, path_action: str) -> ActionResult:
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    try:
        status = {"approve": "approved", "deny": "denied", "cancel": "cancelled"}[path_action]
        body = await _call(ctx, conn, "put", f"/api/v1/time_off/requests/{params.request_id}/status", json_body={"status": status, "note": params.note}, action=action)
        return ActionResult.success(_record(body, params.request_id), f"Time Off request {path_action}.")
    except bc.ClientFail as exc:
        return _error(exc)


@chat.function("approve_time_off_request", "Approve one pending BambooHR Time Off request. This is an explicit HR decision and BambooHR checks your authority.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.approve_time_off_request", effects=["bamboohr.time_off_request.approved"])
async def approve_time_off_request(ctx, params: TimeOffRequestActionParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _request_action(ctx, params, "approving Time Off request", "approve")


@chat.function("deny_time_off_request", "Deny one pending BambooHR Time Off request. This is an explicit HR decision and BambooHR checks your authority.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.deny_time_off_request", effects=["bamboohr.time_off_request.denied"])
async def deny_time_off_request(ctx, params: TimeOffRequestActionParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _request_action(ctx, params, "denying Time Off request", "deny")


@chat.function("cancel_time_off_request", "Cancel a BambooHR Time Off request. This can change leave workflow state; BambooHR remains authoritative.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.cancel_time_off_request", effects=["bamboohr.time_off_request.cancelled"])
async def cancel_time_off_request(ctx, params: TimeOffRequestActionParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _request_action(ctx, params, "cancelling Time Off request", "cancel")


@chat.function("adjust_time_off_balance", "Adjust an employee's BambooHR Time Off balance with an explicit dated reason. This creates a balance-affecting HR record.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.adjust_time_off_balance", effects=["bamboohr.time_off_balance.adjusted"])
async def adjust_time_off_balance(ctx, params: AdjustTimeOffBalanceParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    payload = {"timeOffTypeId": params.time_off_type_id, "amount": params.amount, "date": params.date, "note": params.note}
    try:
        body = await _call(ctx, conn, "put", f"/api/v1/employees/{params.employee_id}/time_off/balance_adjustment", json_body=payload, action="adjusting Time Off balance")
        return ActionResult.success(_record(body), "Time Off balance adjusted.")
    except bc.ClientFail as exc:
        return _error(exc)


@chat.function("get_custom_report", "Run an existing BambooHR custom report by its id. This does not alter the report definition.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.get_custom_report")
async def get_custom_report(ctx, params: ReportParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, params.connection_id, f"/api/v1/custom-reports/{params.report_id}", params={"format": params.format}, label="Custom report")


@chat.function("list_company_file_categories", "List company file categories in BambooHR.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_company_file_categories")
async def list_company_file_categories(ctx, params: NoParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, "", "/files/categories", label="Company file categories")


@chat.function("list_company_files", "List company files BambooHR permits this API key to view. Files remain read-only unless a verified provider write endpoint exists.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_company_files")
async def list_company_files(ctx, params: NoParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, "", "/files", label="Company files")


@chat.function("get_company_file", "Read metadata for one BambooHR company file.", action_type="read", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.get_company_file")
async def get_company_file(ctx, params: CompanyFileParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    try:
        return ActionResult.success(_record(await _call(ctx, conn, "get", f"/files/{params.file_id}", action="reading company file"), params.file_id), "Company file loaded.")
    except bc.ClientFail as exc:
        return _error(exc)


@chat.function("list_webhook_post_fields", "List BambooHR employee/company fields available for webhook payloads before creating a webhook.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_webhook_post_fields")
async def list_webhook_post_fields(ctx, params: NoParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, "", "/api/v1/webhooks/post-fields", label="Webhook post fields")


@chat.function("list_webhooks", "List BambooHR webhook subscriptions configured for the connected company.", action_type="read", chain_callable=True, data_model=GenericRecordList, event="bamboohr-connector.list_webhooks")
async def list_webhooks(ctx, params: NoParams) -> ActionResult:
    """Registered BambooHR connector action."""
    return await _timeoff_read(ctx, "", "/api/v1/webhooks", label="Webhooks")


@chat.function("create_webhook", "Create a BambooHR webhook subscription for explicitly selected fields and an HTTPS endpoint.", action_type="write", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.create_webhook", effects=["bamboohr.webhook.created"])
async def create_webhook(ctx, params: WebhookCreateParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    payload = {"name": params.name, "url": params.url, "monitorFields": params.monitor_fields, "postFields": params.post_fields}
    try:
        return ActionResult.success(_record(await _call(ctx, conn, "post", "/api/v1/webhooks", json_body=payload, action="creating webhook")), "Webhook created.")
    except bc.ClientFail as exc:
        return _error(exc)


@chat.function("get_webhook", "Read one BambooHR webhook subscription.", action_type="read", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.get_webhook")
async def get_webhook(ctx, params: WebhookIdParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    try:
        return ActionResult.success(_record(await _call(ctx, conn, "get", f"/api/v1/webhooks/{params.webhook_id}", action="reading webhook"), params.webhook_id), "Webhook loaded.")
    except bc.ClientFail as exc:
        return _error(exc)


@chat.function("delete_webhook", "Permanently delete a BambooHR webhook subscription. BambooHR will stop delivering events to its endpoint.", action_type="destructive", chain_callable=True, data_model=GenericRecord, event="bamboohr-connector.delete_webhook", effects=["bamboohr.webhook.deleted"])
async def delete_webhook(ctx, params: WebhookIdParams) -> ActionResult:
    """Registered BambooHR connector action."""
    conn, err = await _connected(ctx, params.connection_id)
    if err:
        return err
    try:
        await _call(ctx, conn, "delete", f"/api/v1/webhooks/{params.webhook_id}", action="deleting webhook")
        return ActionResult.success(GenericRecord(id=params.webhook_id, title="Deleted", data={"deleted": True}), "Webhook deleted.")
    except bc.ClientFail as exc:
        return _error(exc)

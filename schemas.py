"""Typed parameter and response contracts for BambooHR Connector."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field
from imperal_sdk import sdl


class NoParams(BaseModel):
    pass


class ConnectionParams(BaseModel):
    connection_id: str = Field("", description="Connection id from list_connections. Omit when only one BambooHR company is connected.")


class ConnectBambooHRParams(BaseModel):
    subdomain: str = Field(..., description="Your BambooHR company subdomain only, e.g. 'acme' for acme.bamboohr.com.")
    api_key: str = Field(..., description="BambooHR API key. It is stored as a secret and never returned.")
    label: str = Field("", description="Optional friendly label for this BambooHR company.")


class DisconnectBambooHRParams(BaseModel):
    connection_id: str = Field(..., description="Connection id to remove, from list_connections.")


class ProviderConnection(sdl.Entity):
    id: str = ""
    title: str = ""
    connected: bool = False
    detail: str = ""
    subdomain: str = ""


class ConnectionList(sdl.Entity):
    id: str = ""
    title: str = ""
    connections: list[ProviderConnection] = Field(default_factory=list)


class GenericRecord(sdl.Entity):
    id: str = ""
    title: str = ""
    restricted_fields: list[str] = Field(default_factory=list)
    data: dict[str, Any] = Field(default_factory=dict)


class GenericRecordList(sdl.Entity):
    id: str = ""
    title: str = ""
    rows: list[GenericRecord] = Field(default_factory=list)
    total: int = 0
    next_cursor: str = ""
    warning: str = ""


class DeleteResult(sdl.Entity):
    title: str = ""
    deleted: bool = False
    id: str = ""


class EmployeeListParams(ConnectionParams):
    fields: list[str] = Field(default_factory=list, description="Employee field names to return. Omit for BambooHR's default identity/job fields.")
    status: str = Field("", description="Optional BambooHR employee status filter, if supported by your account.")
    cursor: str = Field("", description="Cursor from a previous list result.")
    limit: int = Field(50, ge=1, le=100, description="Maximum employees to return.")


class EmployeeIdParams(ConnectionParams):
    employee_id: str = Field(..., description="BambooHR internal employeeId, not the editable Employee #.")
    fields: list[str] = Field(default_factory=list, description="Specific employee fields to retrieve.")


class CreateEmployeeParams(ConnectionParams):
    first_name: str = Field(..., description="Employee's first name.")
    last_name: str = Field(..., description="Employee's last name.")
    fields: dict[str, Any] = Field(default_factory=dict, description="Additional BambooHR employee fields keyed by their exact API field name.")


class UpdateEmployeeParams(ConnectionParams):
    employee_id: str = Field(..., description="BambooHR internal employeeId to update.")
    fields: dict[str, Any] = Field(..., description="Only the exact employee fields to change, keyed by BambooHR field name.")


class ListFieldsParams(ConnectionParams):
    pass


class FieldOptionsParams(ConnectionParams):
    field_id: str = Field(..., description="BambooHR field id from list_fields.")


class TableRowsParams(ConnectionParams):
    employee_id: str = Field(..., description="BambooHR internal employeeId.")
    table: str = Field(..., description="Exact BambooHR employee table name, discovered through list_fields/table metadata.")


class TableRowParams(TableRowsParams):
    row_id: str = Field(..., description="Custom-table row id.")


class CreateTableRowParams(TableRowsParams):
    fields: dict[str, Any] = Field(..., description="Exact table field values to create.")


class UpdateTableRowParams(TableRowParams):
    fields: dict[str, Any] = Field(..., description="Only exact table fields to update.")


class DatasetParams(ConnectionParams):
    dataset: str = Field(..., description="Exact BambooHR Dataset v2 name.")
    fields: list[str] = Field(default_factory=list, description="Dataset field names to return.")
    filter: str = Field("", description="Optional BambooHR Dataset v2 filter expression.")
    order_by: str = Field("", description="Optional Dataset v2 ordering expression.")
    cursor: str = Field("", description="Cursor from a previous dataset result.")
    limit: int = Field(50, ge=1, le=100, description="Maximum rows to return.")


class ReportParams(ConnectionParams):
    report_id: str = Field(..., description="Existing BambooHR custom report id.")
    format: str = Field("JSON", description="Requested BambooHR report format, normally JSON.")


class TimeOffRequestListParams(ConnectionParams):
    start: str = Field("", description="Optional start date YYYY-MM-DD.")
    end: str = Field("", description="Optional end date YYYY-MM-DD.")
    status: str = Field("", description="Optional request status filter.")


class TimeOffEmployeeParams(ConnectionParams):
    employee_id: str = Field(..., description="BambooHR internal employeeId.")


class CreateTimeOffRequestParams(TimeOffEmployeeParams):
    time_off_type_id: str = Field(..., description="Time Off type id.")
    start: str = Field(..., description="First day, YYYY-MM-DD.")
    end: str = Field(..., description="Last day, YYYY-MM-DD.")
    amount: float | None = Field(None, description="Optional duration amount where BambooHR requires it.")
    notes: str = Field("", description="Optional request note.")


class TimeOffRequestActionParams(ConnectionParams):
    request_id: str = Field(..., description="Time Off request id.")
    note: str = Field("", description="Optional HR note recorded with this action.")


class AdjustTimeOffBalanceParams(TimeOffEmployeeParams):
    time_off_type_id: str = Field(..., description="Time Off type id to adjust.")
    amount: float = Field(..., description="Positive or negative balance adjustment according to BambooHR API rules.")
    date: str = Field(..., description="Effective date YYYY-MM-DD.")
    note: str = Field("", description="Reason for the adjustment.")


class CompanyFileParams(ConnectionParams):
    file_id: str = Field(..., description="Company file id.")


class WebhookCreateParams(ConnectionParams):
    name: str = Field(..., description="Friendly name for this BambooHR webhook.")
    url: str = Field(..., description="HTTPS endpoint BambooHR should call.")
    monitor_fields: list[str] = Field(default_factory=list, description="BambooHR field names to monitor.")
    post_fields: list[str] = Field(default_factory=list, description="BambooHR field names to include in webhook payloads.")


class WebhookIdParams(ConnectionParams):
    webhook_id: str = Field(..., description="Webhook id from list_webhooks.")


class AuditParams(ConnectionParams):
    days_pending: int = Field(14, ge=1, le=365, description="Age threshold for a potentially stale pending Time Off request.")


class WorkforceSnapshotParams(ConnectionParams):
    group_by: list[str] = Field(default_factory=lambda: ["department", "location", "status"], description="Non-sensitive employee fields to group by.")


class DataGapsParams(ConnectionParams):
    fields: list[str] = Field(..., min_length=1, description="Non-sensitive employee fields to check for blank values.")
    limit: int = Field(100, ge=1, le=500, description="Maximum incomplete employee rows to return.")


class PublicOperationListParams(ConnectionParams):
    query: str = Field("", description="Optional word or path fragment to filter BambooHR's official public API catalogue.")
    limit: int = Field(100, ge=1, le=332, description="Maximum catalogue rows to return.")


class PublicOperationParams(ConnectionParams):
    operation_id: str = Field(..., description="Exact operation id from list_public_api_operations.")
    path_params: dict[str, str] = Field(default_factory=dict, description="Values for every {placeholder} in the official operation path.")
    query: dict[str, Any] = Field(default_factory=dict, description="Optional query parameters accepted by the selected BambooHR operation.")
    payload: dict[str, Any] = Field(default_factory=dict, description="JSON request body for an official write operation. Omit for reads.")

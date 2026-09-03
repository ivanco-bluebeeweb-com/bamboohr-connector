"""BambooHR operational panel. Sidebar intentionally has no cards.

Every input has a visible label and a contextual placeholder. Setup instructions
live exclusively in the help dialog; App settings is the single final sidebar
button, in accordance with UI_INTERFACE_STANDARD.md.
"""
from __future__ import annotations

from imperal_sdk import ui

import bamboohr_client as bc
from app import ext
import handlers as h


def _settings_button() -> ui.UINode:
    return ui.Button("App settings", variant="secondary", size="sm", full_width=True,
                     icon="settings", on_click=ui.Call("__panel__bamboohr_settings"))


def _connections(connections: list[dict]) -> ui.UINode:
    if not connections:
        return ui.Text("No BambooHR companies connected yet.", variant="caption")
    nodes: list[ui.UINode] = []
    for index, conn in enumerate(connections):
        if index:
            nodes.append(ui.Divider())
        subdomain = conn.get("subdomain", "")
        nodes.append(ui.Stack(direction="v", gap=1, children=[
            ui.Text(conn.get("label") or f"{subdomain}.bamboohr.com", variant="body"),
            ui.Text(f"{subdomain}.bamboohr.com", variant="caption"),
        ]))
    return ui.Stack(direction="v", gap=2, align="stretch", children=nodes)


def _connect_form() -> ui.UINode:
    return ui.Stack(direction="v", gap=3, align="stretch", children=[
        ui.Button("How do I set this up?", variant="ghost", size="sm", icon="HelpCircle",
                  on_click=ui.Call("__panel__bamboohr_connect_help")),
        ui.Button("Log in with BambooHR (OAuth 2.0 / SSO)", variant="primary", size="sm", full_width=True, icon="login"),
        ui.Divider(),
        ui.Text("Or connect via API Key & Subdomain", variant="caption"),
        ui.Form(action="connect_bamboohr", submit_label="Verify and connect", children=[
            ui.Stack(direction="v", gap=1, align="stretch", children=[
                ui.Text("Company subdomain", variant="caption"),
                ui.Input(param_name="subdomain", placeholder="e.g. acme for acme.bamboohr.com"),
            ]),
            ui.Stack(direction="v", gap=1, align="stretch", children=[
                ui.Text("API key", variant="caption"),
                ui.Password(param_name="api_key", placeholder="Your BambooHR API key"),
            ]),
            ui.Stack(direction="v", gap=1, align="stretch", children=[
                ui.Text("Label (optional)", variant="caption"),
                ui.Input(param_name="label", placeholder="e.g. Acme production HRIS"),
            ]),
        ]),
    ])


def _employee_rows(rows: list[dict]) -> ui.UINode:
    if not rows:
        return ui.Text("No visible employees found yet.", variant="caption")
    nodes: list[ui.UINode] = []
    for index, employee in enumerate(rows):
        if index:
            nodes.append(ui.Divider())
        name = employee.get("displayName") or " ".join(filter(None, [employee.get("firstName"), employee.get("lastName")])) or employee.get("employeeId", "Employee")
        subtitle = " · ".join(filter(None, [str(employee.get("jobTitle", "")), str(employee.get("department", ""))]))
        nodes.append(ui.Stack(direction="v", gap=1, children=[ui.Text(str(name), variant="body"), ui.Text(subtitle or "Employee record", variant="caption")]))
    return ui.Stack(direction="v", gap=2, align="stretch", children=nodes)


@ext.panel("bamboohr_main", slot="left", title="BambooHR", icon="🌿", default_width=320, min_width=260, max_width=420)
async def bamboohr_main_panel(ctx, **kwargs) -> ui.UINode:
    connections = await h._load(ctx)
    header = ui.Header(text="BambooHR", level=2, subtitle="Employee records, Time Off and HR operations")
    children: list[ui.UINode] = [header, ui.Text("Connected companies", variant="subtitle"), _connections(connections), ui.Divider(), _connect_form()]
    if connections:
        employees: list[dict] = []
        try:
            body = await bc.request(ctx, "get", connections[0]["subdomain"], connections[0]["api_key"], "/employees", params={"limit": 8}, action="load sidebar employees")
            employees = body.get("data", []) if isinstance(body, dict) else []
        except bc.ClientFail:
            pass
        children.extend([ui.Divider(), ui.Text("Recent employee roster", variant="subtitle"), _employee_rows(employees)])
        children.extend([
            ui.Divider(),
            ui.Button("View workforce dashboard", variant="primary", size="sm", full_width=True,
                      icon="Users", on_click=ui.Call("__panel__bamboohr_center")),
        ])
    children.extend([ui.Divider(), _settings_button()])
    return ui.Stack(direction="v", gap=4, align="stretch", children=children)


@ext.panel("bamboohr_connect_help", slot="center", title="How to connect BambooHR", center_overlay=True)
async def bamboohr_connect_help(ctx, **kwargs) -> ui.UINode:
    return ui.Dialog(title="How to connect BambooHR", content=ui.Stack(direction="v", gap=3, children=[
        ui.Text("1. In BambooHR, open your account settings and create or locate an API key with the minimum HR permissions your workflow needs."),
        ui.Text("2. Copy only the company subdomain from your BambooHR address. For acme.bamboohr.com, enter acme."),
        ui.Text("3. Paste the API key in the connection form. Imperal verifies it before saving it in the secret vault."),
        ui.Divider(),
        ui.Alert(title="Permission-aware", message="BambooHR continues to enforce every API-key and field-level permission. Restricted values are never inferred or bypassed.", type="warning"),
        ui.Link(label="Open BambooHR API documentation", href="https://documentation.bamboohr.com/"),
    ]), confirm_label="", cancel_label="Close")


@ext.panel("bamboohr_center", slot="center", title="BambooHR", icon="🌿", center_overlay=True)
async def bamboohr_center_panel(ctx, **kwargs) -> ui.UINode:
    """Post-connect main screen: a workforce snapshot (grouped by
    department/location/status) plus a pending Time Off review queue."""
    connections = await h._load_connections(ctx)
    if not connections:
        return ui.Empty(message="Connect a BambooHR company from the sidebar to see it here.", icon="🌴")

    import handlers_insights as hi
    from schemas import WorkforceSnapshotParams, AuditParams

    body: list[ui.UINode] = [ui.Text("Workforce snapshot", variant="subtitle")]
    snap_result = await hi.get_workforce_snapshot(ctx, WorkforceSnapshotParams())
    if snap_result.success and snap_result.data and snap_result.data.rows:
        for row in snap_result.data.rows:
            counts = (row.data or {}).get("counts", {})
            emp_count = (row.data or {}).get("employee_count", 0)
            top = sorted(counts.items(), key=lambda kv: -kv[1])[:6]
            body.append(ui.KeyValue(
                columns=2,
                items=[{"key": k, "value": str(v)} for k, v in top] or [{"key": row.title, "value": "—"}],
            ))
            body.append(ui.Text(f"{row.title} · {emp_count} employee(s)", variant="caption"))
        if snap_result.data.warning:
            body.append(ui.Alert(title="Note", message=snap_result.data.warning, type="warning"))
    else:
        body.append(ui.Text("No workforce data available.", variant="caption"))

    body.append(ui.Divider())
    body.append(ui.Text("Pending time off requests (review queue)", variant="subtitle"))
    audit_result = await hi.audit_hr_operations(ctx, AuditParams())
    if audit_result.success and audit_result.data and audit_result.data.rows:
        for row in audit_result.data.rows[:20]:
            body.append(ui.Stack(direction="h", gap=2, align="center", children=[
                ui.Badge(label="PENDING", color="yellow"),
                ui.Text(row.title or row.id, variant="caption"),
            ]))
    else:
        body.append(ui.Text("No stale pending requests found.", variant="caption"))

    return ui.Stack(direction="v", gap=3, align="stretch", children=body)
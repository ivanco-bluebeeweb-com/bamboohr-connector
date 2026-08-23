"""The single BambooHR App settings screen: connection management only."""
from __future__ import annotations

from imperal_sdk import ui
from app import ext
import handlers as h


def _row(connection: dict) -> ui.UINode:
    subdomain = connection.get("subdomain", "")
    return ui.Stack(direction="v", gap=1, align="start", children=[
        ui.Text(connection.get("label") or f"{subdomain}.bamboohr.com", variant="body"),
        ui.Text(f"{subdomain}.bamboohr.com", variant="caption"),
        ui.Button("Disconnect", variant="danger", size="sm", on_click=ui.Call("disconnect_bamboohr", {"connection_id": connection.get("id", "")})),
    ])


@ext.panel("bamboohr_settings", slot="center")
async def bamboohr_settings_panel(ctx) -> ui.UINode:
    connections = await h._load(ctx)
    if not connections:
        body: list[ui.UINode] = [ui.Text("Connections", variant="heading"), ui.Text("No BambooHR companies connected yet.", variant="caption")]
    else:
        body = [ui.Text("Connections", variant="heading")]
        for index, connection in enumerate(connections):
            if index:
                body.append(ui.Divider())
            body.append(_row(connection))
    return ui.Stack(direction="v", gap=3, align="start", children=body)

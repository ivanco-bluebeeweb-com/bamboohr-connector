# BambooHR Connector — Preparation

**Status:** Discovery and preparation complete; implementation has not started.  
**Product owner:** vlad@bluebeeweb.com  
**Prepared:** 2026-08-23, v0.1  
**Vikunja task:** #2326, BBW Imperal Apps — `[App Development] BambooHR Connector`.

## 1. Passport

**Marketplace name:** BambooHR  
**Internal app id:** `bamboohr-connector`  
**Summary:** A BYOK connector for a company's BambooHR HRIS. It gives authorised HR users controlled access to employee records, field metadata, custom tables, Time Off, reports/datasets, company files and webhooks, plus read-only Imperal workforce efficiency reports.

The app is being built now because Imperal needs an HRIS-native operational surface rather than asking HR teams to manually export staff lists or move between BambooHR and other operational systems for routine questions.

## 2. Problem statement

When an HR manager or people-operations lead needs an accurate answer about the workforce, employee data completeness, pending leave or a BambooHR change, they currently switch between HRIS views, exports and spreadsheets. That loses time, hides field-level permission limits and makes ordinary follow-up work fragile.

The connector keeps BambooHR as the system of record. Imperal reads and acts through the caller's existing BambooHR permissions, and adds only transparent, read-only cross-resource summaries.

## 3. Audience, roles and access

| Role | Need | Access model |
|---|---|---|
| HR administrator | Maintain employees, Time Off records and webhook integrations | BambooHR API key governs actual provider permissions; Imperal action is explicit |
| HR operations | Find roster data, resolve leave workload and gaps | Read access, with restricted fields visibly identified |
| People manager | Review their permitted team data and leave requests | BambooHR permissions decide all scope; no privilege escalation |
| IT / integration owner | Connect account and manage webhooks | Owns BYOK secret and endpoint configuration |

No tool automates hiring, firing, compensation, promotion, disciplinary action or any employment decision.

## 4. User journeys and human decision points

### P0: answer a workforce or leave question safely

1. User connects a BambooHR company using subdomain and API key.
2. User lists employees or Time Off requests with explicitly selected fields/filters.
3. Connector returns actual BambooHR data and marks fields that BambooHR restricted.
4. User may run a workforce snapshot or pending-leave report.
5. Any employee, leave or webhook write remains a separately invoked operation with a clear provider-side effect.

### HR data maintenance

1. User reads fields/options before forming an employee or custom-table update.
2. User supplies only the desired changed data.
3. Connector sends exactly that payload to BambooHR and returns the provider result.

### Time Off processing

1. User reviews types, balances, existing requests and history.
2. User creates, approves, denies, cancels or adjusts only through a distinct named operation.
3. BambooHR is the final permission and workflow authority.

## 5. Value and success metrics

- An authorised user can connect, list employees and see restrictions without leaving Imperal.
- HR can produce a bounded workforce snapshot or leave queue without a spreadsheet export.
- Every provider-side write is represented by a dedicated, discoverable tool name.
- No secret is returned from a handler, panel, report or error body.
- All app tools have explicit pricing before marketplace review.

## 6. Scope, non-scope and safety boundary

### In scope

- Multi-company BYOK connections with BambooHR API key authentication.
- Publicly documented Employee, field/option, custom-table, Dataset v2, custom report, Time Off, company file and webhook capabilities.
- Imperal value-add reports limited to data the caller can read.

### Not in scope

- Browser automation, scraping or bypassing BambooHR permissions.
- Payroll, benefits, ATS, performance, onboarding or offboarding APIs without verified public API support.
- Automated HR/employment decisions or any inference from protected/sensitive attributes.
- Company-file writes until an official endpoint is verified.

### Safety boundary

Potentially sensitive data includes compensation, date of birth, government identifiers, bank information, medical/leave data and employee personal contact details. The connector passes user-supplied values to BambooHR only for the requested action, avoids diagnostic logging of raw values, never echoes connection credentials, and keeps aggregate reports restricted to explicit, non-sensitive fields.

## 7. Data, privacy and integration map

| Data/resource | Direction | Storage | Control |
|---|---|---|---|
| BambooHR subdomain/API key | Imperal → BambooHR | Imperal secret only | Connection owner; never returned |
| Employee, Time Off, report data | BambooHR → Imperal response | Transient tool response | BambooHR API-key permissions and restricted-field signals |
| Employee/table/time-off writes | Imperal → BambooHR | No local shadow copy | Explicit action; BambooHR validates permissions |
| Webhook configuration | Both | BambooHR plus connection configuration | Explicit create/delete operations |

## 8. P0 definition and acceptance criteria

**Primary outcome:** An authorised HR user can connect one BambooHR company, inspect employees and Time Off status, then obtain one accurate workforce/leave answer without a manual export.

**Acceptance criteria:**

1. `connect_bamboohr` validates credentials without returning them.
2. Employee list/get returns the provider's `_restrictedFields` information when present.
3. Employee create/update and each Time Off state-changing action use typed parameters and are separate tools.
4. Reports/datasets use bounded pagination/output parameters.
5. A value-add workforce snapshot explicitly warns when restricted data makes a grouping incomplete.
6. The operational sidebar offers one `App settings` button and no duplicate sidebar instructions.

## 9. Imperal panel UX map

| State | Sidebar / central presentation | Recovery |
|---|---|---|
| Not connected | Labelled Subdomain and API key inputs, contextual placeholders, full-width form | Connect action explains rejected credentials without showing key |
| Connected | Plain connection/status summary and workforce quick view | Refresh data or open App settings |
| Empty workforce/result | Clear no-data state, not an invented zero | Check BambooHR permissions/filters |
| Restricted field | Field-level notice alongside result | User changes BambooHR permission outside Imperal |
| Provider error | Short API-result explanation | Retry or correct inputs; no raw secret exposure |

Panels follow `UI_INTERFACE_STANDARD.md`: full-width form container/content, labels on every input, contextual placeholders, no decorative cards in the sidebar, exactly one secondary `App settings` button at the bottom of the sidebar, and all connection/disconnect controls only in settings.

## 10. Safety, approvals and audit trail

- Read operations can run immediately inside the BambooHR API key's existing rights.
- Creating/updating employee records, creating/modifying table rows, creating/acting on Time Off and creating/deleting webhooks are explicit provider-side writes.
- Delete operations are named destructive tools and must not be hidden as updates.
- Approval/denial of Time Off is a named human action; no bulk autonomous decisioning is supplied.
- Connection mutation, webhook mutation and all BambooHR writes are preserved through Imperal's action audit trail.
- Missing permissions fail closed with a clear provider response; the connector never retries a write under altered credentials.

## 11. Discovery and validation plan

- Documentation discovery is recorded in `CONNECTOR_DISCOVERY.md`.
- Local validation: compile modules, import `main`, run `imperal validate .`, verify every manifest tool is priced, and run static contract checks.
- Scenario validation will use safe mocked/seeded responses only: no production employee PII is needed.
- Core scenarios: restricted-field roster, paginated roster, employee patch, pending request review, report/dataset paging, webhook lifecycle, multi-connection selection and incomplete snapshot warning.

## 12. Implementation plan and delivery statuses

| Vertical slice | Flow | Panel location | Test / live criterion | Status |
|---|---|---|---|---|
| Connection | Connect/list/disconnect one company | Sidebar + App settings | Secret-safe import and validation | planned |
| Employee operations | List/get/create/update, fields/options/tables | Main tools + workforce panel | Restricted fields and patch payload scenarios | planned |
| Time Off | Balances, requests, history and decisions | Main tools + leave panel | Request lifecycle scenarios | planned |
| Reporting | Datasets/reports/company files | Main tools | Pagination/bounded response scenarios | planned |
| Webhooks | Event-field discovery and lifecycle | App settings | Webhook create/list/delete contract check | planned |
| Efficiency | Snapshot, leave queue, gaps, audit | Main panel | Incomplete-data warning scenario | planned |

### Further development roadmap

| Priority | Slice | Entry condition |
|---|---|---|
| P1 | Add newly published BambooHR public endpoints | BambooHR documents a stable endpoint absent from the current reference and a pilot identifies a concrete need |
| P2 | Cross-app workflow suggestions (for example, approved leave → calendar) | At least three pilots request the same human-approved workflow and the target connector offers a safe documented action |
| P3 | HR analytics trend views | A pilot has agreed, anonymised metric definitions and confirms that current snapshot reports are used weekly |

## 13. Decision log

| Date | Decision | Reason |
|---|---|---|
| 2026-08-23 | Release scope is Tier 1 + 2 + 3 | User explicitly requested maximum functionality in the opening request |
| 2026-08-23 | BYOK Basic-auth connection | BambooHR's documented API-key model; prevents Imperal brokering HRIS access |
| 2026-08-23 | No automated employment decisions | Necessary HR privacy/safety boundary; BambooHR remains system of record |
| 2026-08-23 | Company files are read-only until a write endpoint is verified | Never invent an external write API |

## 14. Live verification log

No deployment has occurred. This section will record manifest validation, deployment commit verification, panel flow test and marketplace review status once implementation is complete.

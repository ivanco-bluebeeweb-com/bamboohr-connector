# BambooHR Connector — Connector Discovery

**Discovery date:** 2026-08-23  
**Status:** complete — Tier 1 + Tier 2 + Tier 3 approved by the user's explicit original request to build BambooHR “in maximum form with every available provider-side function and every possible internal efficiency function.” Per `CONNECTOR_DISCOVERY_STANDARD.md`, no separate scope question is needed.

---

## 1. Target service and authoritative sources

BambooHR is a cloud HRIS for employee records, directories, time off, custom reports and controlled HR data administration. This connector targets BambooHR's public API only; it does not scrape the BambooHR browser UI or bypass BambooHR's role and field permissions.

Authoritative sources reviewed on 2026-08-23:

- https://documentation.bamboohr.com/reference/list-employees
- https://documentation.bamboohr.com/reference/create-employee
- https://documentation.bamboohr.com/reference/update-employee
- https://documentation.bamboohr.com/reference/get-data-from-dataset-v2
- https://documentation.bamboohr.com/reference/get-report-by-id
- https://documentation.bamboohr.com/reference/time-off
- https://documentation.bamboohr.com/reference/create-time-off-request
- https://documentation.bamboohr.com/reference/get-time-off-balance
- https://documentation.bamboohr.com/reference/get-employee-table-data
- https://documentation.bamboohr.com/reference/list-company-files
- https://documentation.bamboohr.com/reference/webhooks
- https://documentation.bamboohr.com/reference/create-webhook
- https://documentation.bamboohr.com/docs/table-name-fields

BambooHR's documentation directs API consumers to its `llms.txt` catalogue and Markdown/OpenAPI reference pages. The complete public OpenAPI document was downloaded from `https://openapi.bamboohr.io/main/latest/docs/openapi/public-openapi.yaml` on 2026-08-23 and contains 332 documented method/path operations. The connector generates a local, constrained catalogue from that source: every documented operation is discoverable and executable only through its exact official method/path pair; arbitrary URLs are not accepted.

## 2. Critical implementation facts

1. **Connection model.** BambooHR uses a company subdomain plus an API key sent through HTTP Basic authentication. This is a BYOK connector: both values are stored only as Imperal secrets and never returned in handler output or panel state.
2. **Employee ID is not Employee #.** `employeeId` is BambooHR's internal identifier; Employee # is editable business data. The connector must use the internal ID for API paths and make that distinction explicit in tool descriptions.
3. **Field-level permissions are authoritative.** Employee fields the credentials cannot read may return `null` and list in `_restrictedFields`. The connector must preserve the restriction information and must not report aggregate conclusions as complete when protected fields were suppressed.
4. **Employee roster is cursor-paginated.** Current employee listing returns `data`, `meta` and navigation links. The connector exposes pagination instead of silently truncating the roster.
5. **Employee custom tables are separate.** A custom table has a distinct row API and table-specific field vocabulary. The connector discovers table/field names first and uses only exact names supplied by BambooHR.
6. **Dataset API v2 is distinct from employee field listing.** Dataset requests have their own report-oriented vocabulary, filtering and paging. The connector must not confuse a Dataset v2 field with a regular employee field.
7. **Time Off has request and history lifecycles.** A request is approved before it records usage in time-off history. History entries change balances. Approval, cancellation and balance adjustment must be explicit HR operations, not hidden inside a generic update.
8. **Webhooks are BambooHR-to-Imperal notifications.** They notify subscribed employee or company changes. The public API includes subscription setup, available post fields and delivery-log inspection; a connector must treat an external endpoint/secret as sensitive configuration.
9. **Company files are business records.** They are read-only in this release unless a current public upload/update endpoint is verified. The connector will never invent a file write endpoint.
10. **Sensitive HR data.** Compensation, dates of birth, identifiers, banking and medical/leave data are potentially sensitive. The connector uses explicit requested fields, excludes secrets from all output, and does not perform automated employment decisions.

## 3. Capability map

| Service domain | Direction | Official capability | Connector scope |
|---|---|---|---|
| Connection / company metadata | Both | API key auth, company/subdomain context | Connect, verify, list/disconnect connections; account health context |
| Employees | Both | list, get, create, update, status/directory information | Complete supported employee CRUD excluding irreversible offboarding actions not verified in public docs |
| Fields and custom tables | Ingress / Egress | list fields, field options, employee table rows | Field/table discovery; list/get/create/update/delete table rows only where verified |
| Datasets and reports | Ingress | Dataset v2 data, custom report retrieval | Dataset query and report execution with bounded output |
| Time Off | Both | types, policies, balances, requests, history, approval/cancel/adjustment endpoints | Full permission-respecting request, review, history and balance workflows |
| Company files | Ingress | categories and company file listing/details | Read-only catalogue and item access |
| Webhooks | Both | post fields, subscriptions, logs | Create/list/get/delete subscriptions and inspect delivery logs |
| Imperal HR operations | Internal | no provider endpoint required | Workforce snapshot, upcoming leave queue, data-access audit, stale approval report |

## 4. Tier 1 — key workflows

1. Securely connect and verify one BambooHR company.
2. Browse/search employees with field-level restriction visibility.
3. Read an employee profile and create/update an employee with only explicitly provided fields.
4. Discover BambooHR employee fields, options and custom-table schemas before using them.
5. Read Time Off types, balances, requests and history; create a request; act on a pending request only when BambooHR permission permits it.
6. Run an existing report or bounded Dataset v2 query.
7. Create and monitor BambooHR webhooks.

## 5. Tier 2 — complete public-API coverage

- Employee directory/status, custom table rows and field options.
- Report metadata/data and Dataset v2 field/data access.
- Time-off assignments, balance adjustments and manual history entries where officially exposed.
- Company file categories/files.
- Webhook event field catalogue, individual subscriptions and delivery logs.

**Boundary:** BambooHR modules absent from the public API or not documented for the caller's plan/permissions are surfaced as unavailable; the connector never claims to manage onboarding, payroll, benefits, performance, ATS or payroll data merely because BambooHR may expose those in its UI/product plans.

## 6. Tier 3 — Imperal value-add

| Tool | Value | Safety behavior |
|---|---|---|
| `get_workforce_snapshot` | Headcount/status/location/department summary built from fields the caller can read | Warns if restricted fields make a grouping incomplete |
| `get_upcoming_time_off_queue` | One chronological leave queue with pending/approved separation | Does not approve anything |
| `audit_bamboohr_account` | Aggregated account health: employee visibility, pending leave workload, stale webhooks | Read-only; no HR decisioning |
| `get_stale_time_off_requests` | Flags requests pending longer than the requested period | Read-only; HR decides action |
| `find_employee_data_gaps` | Finds missing values only for caller-selected non-sensitive fields | Explicit field allow-list; no protected defaults |
| `list_public_api_operations` + `call_public_api_operation` | Full current public API coverage through BambooHR’s 332-operation official OpenAPI catalogue, including domains not appropriate for a brittle bespoke one-tool-per-endpoint surface | Only exact method/path pairs from the checked-in official catalogue are accepted; arbitrary URLs are impossible. The generic call is destructive-gated because its selected operation may change or delete provider data. |

## 7. Release decision

The user asked for maximum provider-side and internal functionality in the first message. This is the explicit exception in Step 5 of `CONNECTOR_DISCOVERY_STANDARD.md`; therefore this release includes **Tier 1 + Tier 2 + Tier 3**.

## 8. Validation plan and open constraints

1. Use `imperal-sdk==5.11.0`, with every chat handler taking a typed Pydantic params model.
2. Compile every module, import `main`, run `imperal validate .`, then test manifest/tool-price coverage.
3. Confirm every write path against a documented endpoint before submission. A missing or subscription-gated BambooHR endpoint is a technical scope boundary, not an invitation to guess.
4. Configure pricing before marketplace submission. Submit only if validation has no technical blockers.

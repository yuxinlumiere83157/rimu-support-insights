# Rimu Support Insights — L2 Operational Analytics (Power BI PBIP)

[![CI](https://github.com/yuxinlumiere83157/rimu-support-insights/actions/workflows/ci.yml/badge.svg)](https://github.com/yuxinlumiere83157/rimu-support-insights/actions/workflows/ci.yml)
![Format](https://img.shields.io/badge/Power%20BI-PBIP%20%2F%20TMDL%20%2F%20PBIR-F2C811)
![Dataset](https://img.shields.io/badge/data-100%25%20synthetic%20(2%2C460%20tickets)-1d4ed8)
![License](https://img.shields.io/badge/license-MIT-slate)

**Business question:** *Where are L2 support queues breaching SLA, accumulating backlog, or escalating to L3 engineering — and which recurring SwitchDesk triage rules and safety overrides drive that workload?*

A source-controlled **Power BI Project (`.pbip`)** built for an L2 Support Manager at **Rimu Energy (`ZRMU`, fictional NZ electricity retailer)**. The semantic model uses **TMDL** and the 4-page report uses **PBIR**, so every measure, relationship, and visual layout is plain-text and Git-diffable.

Companion portfolio repositories for Rimu Energy (`ZRMU`):
- [switchdesk-nz](https://github.com/yuxinlumiere83157/switchdesk-nz) — deterministic L2 triage rules (`RULE-001`–`RULE-010`, `RULE-999`), SLA matrix, and safety modifiers (`MOD-MDC-01`, `MOD-DISC-02`)
- [datafix-casebook](https://github.com/yuxinlumiere83157/datafix-casebook) — transactional SQL Server production data-fix runbooks
- [servicenow-utility-support](https://github.com/yuxinlumiere83157/servicenow-utility-support) — ServiceNow Fluent billing-exception triage app

> **Synthetic data notice:** Every ticket, ICP (`999...Z1`–`Z4`), participant code (`ZRMU`, `ZTR1`–`ZTR4`, `ZMP1`–`ZMP3`, `ZDN1`–`ZDN4`), and metric in `data/` is **100% synthetic** and deterministically generated (`seed=20260331`). Automated tests fail CI if real NZ energy market entities appear.

---

## Report Pages

All four pages share consistent **Month**, **Priority**, and **Support Group** slicers on a `1280×720` canvas styled with [`RimuEnergyTheme.json`](pbi/RimuSupportInsights.Report/StaticResources/RegisteredResources/RimuEnergyTheme.json).

*(Export screenshots from Power BI Desktop into `docs/screenshots/` using the filenames below after your first local refresh.)*

| Page | Manager Question Answered | Screenshot Slot |
| :--- | :--- | :--- |
| **1. Operations Overview** | How are intake, resolved volume, P1s, MDC volume, and tier load trending across FY26? | `docs/screenshots/01-operations-overview.png` |
| **2. SLA Performance** | Where are net resolution SLAs breaching, how skewed is Mean vs Median TTR, and how much time is spent paused on external parties? | `docs/screenshots/02-sla-performance.png` |
| **3. Escalation & Backlog** | Is end-of-month WIP backlog growing, how often do tickets escalate L1→L2→L3 or reopen, and how many `MOD-MDC-01` / `MOD-DISC-02` overrides fired? | `docs/screenshots/03-escalation-backlog.png` |
| **4. Root Cause by Rule** | Which SwitchDesk rules (`RULE-001`..`RULE-999`) drive the most volume, breaches, L3 engineering demand, and linked KB usage? | `docs/screenshots/04-root-cause-by-rule.png` |

<!-- Uncomment after exporting PNGs from Power BI Desktop:
![Operations Overview](docs/screenshots/01-operations-overview.png)
![SLA Performance](docs/screenshots/02-sla-performance.png)
![Escalation & Backlog](docs/screenshots/03-escalation-backlog.png)
![Root Cause by Rule](docs/screenshots/04-root-cause-by-rule.png)
-->

---

## Data Model (Star Schema)

Defined in TMDL under [`pbi/RimuSupportInsights.SemanticModel/definition/`](pbi/RimuSupportInsights.SemanticModel/definition/). Implicit measures are disabled (`discourageImplicitMeasures`); all KPIs live in `_Measures`.

```mermaid
erDiagram
    DimDate ||--o{ FactTickets : "date_key -> created_date_key (active)"
    DimDate ||--o{ FactTickets : "date_key -> resolved_date_key (inactive)"
    DimPriority ||--o{ FactTickets : "priority_id"
    DimRule ||--o{ FactTickets : "rule_id"
    DimGroup ||--o{ FactTickets : "group_id -> assignment_group_id"

    FactTickets {
        string ticket_id PK
        int created_date_key FK
        int resolved_date_key FK
        string priority_id FK
        string rule_id FK
        string assignment_group_id FK
        string status
        string modifier_applied
        int is_mdc
        string escalation_path
        int sla_target_minutes
        int pause_minutes
        int net_resolution_minutes
        int sla_breached
        int reopen_count
    }
    DimDate {
        int date_key PK
        date date
        string year_month
        string nz_fy
    }
    DimPriority {
        string priority_id PK
        string priority_label
        int resolution_target_minutes
        int can_pause
    }
    DimRule {
        string rule_id PK
        string rule_name
        string category_label
        string primary_kb
    }
    DimGroup {
        string group_id PK
        string group_name
        string support_tier
    }
```

**Modelling choices:**
- **Active vs. inactive date role:** `created_date_key` is active for intake and SLA cohort analysis; `resolved_date_key` is inactive and invoked via `USERELATIONSHIP` for throughput (`Resolved Tickets (By Resolved Date)`).
- **Semi-additive backlog:** `Backlog (Open EOP)` clears the `DimDate` filter and counts tickets created on or before the period's max date that were still unresolved after that date, preventing double-counting across months.
- **Pause-adjusted net SLA:** P1 tickets (including all `MOD-MDC-01` overrides) never pause (`pause_minutes = 0`). P2–P4 tickets subtract external wait time (losing trader / MEP) before evaluating net resolution SLA.

---

## Key DAX Measures

Full definitions live in [`_Measures.tmdl`](pbi/RimuSupportInsights.SemanticModel/definition/tables/_Measures.tmdl).

| Measure | Folder | Definition |
| :--- | :--- | :--- |
| **Total Tickets** | Volume & Priority | `COUNTROWS('FactTickets')` |
| **P1 Tickets** | Volume & Priority | `CALCULATE([Total Tickets], 'DimPriority'[priority_id] = "P1")` |
| **MDC Tickets** | Volume & Priority | `CALCULATE([Total Tickets], 'FactTickets'[is_mdc] = 1)` |
| **SLA Attainment %** | SLA Performance | `DIVIDE([SLA Met Tickets], [Resolved Tickets])` |
| **SLA Breaches** | SLA Performance | `CALCULATE(COUNTROWS('FactTickets'), 'FactTickets'[sla_breached] = 1)` |
| **Median TTR (Hours)** | Resolution Speed | `DIVIDE(CALCULATE(MEDIAN('FactTickets'[net_resolution_minutes]), 'FactTickets'[status] = "Resolved"), 60)` |
| **Mean TTR (Hours)** | Resolution Speed | `DIVIDE(CALCULATE(AVERAGE('FactTickets'[net_resolution_minutes]), 'FactTickets'[status] = "Resolved"), 60)` |
| **Backlog (Open EOP)** | Escalation, Reopen & Backlog | Count of tickets with `created_date_key <= MAX(DimDate[date_key])` and `resolved_date_key` blank or `> MAX(DimDate[date_key])` |
| **Escalation Rate %** | Escalation, Reopen & Backlog | `DIVIDE([Escalated Tickets], [Total Tickets])` |
| **Reopen Rate %** | Escalation, Reopen & Backlog | `DIVIDE([Reopened Tickets], [Total Tickets])` |

---

## Regenerate Data & Run Tests

Requires **Python 3.11+**. The generator uses the standard library only; `pytest` is the only dev dependency.

```bash
pip install -r requirements.txt

# Regenerate the 12-month FY26 synthetic CSVs deterministically (seed=20260331)
python -m generator.generate_data --out data --seed 20260331 --tickets 2460

# Run unit tests, committed-data checks, and PBIP/TMDL/PBIR binding checks
pytest -v

# Run standalone CSV validation
python -m generator.validate_data --data-dir data
```

## Open & Refresh in Power BI Desktop

1. Open **`pbi/RimuSupportInsights.pbip`** in **Power BI Desktop** (latest GA release supporting PBIP/TMDL/PBIR).
2. Go to **Home → Transform data → Edit parameters**, set **`DataFolder`** to the absolute path of this repository's `data` folder (for example `C:\repos\rimu-support-insights\data`), and click **OK**.
3. Click **Refresh** to load all 5 CSV tables (`2,460` synthetic FY26 tickets across `365` days).
4. Inspect all four report pages, verify visual formatting, and export screenshots (`File → Export → Export to PDF` or per-page PNGs into `docs/screenshots/`).

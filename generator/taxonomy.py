"""Domain taxonomy aligned with SwitchDesk NZ for Rimu Energy (ZRMU, fictional).

All entities, participant codes, ICPs, rules, and targets are 100% synthetic.
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple


RETAILER_CODE = "ZRMU"
RETAILER_NAME = "Rimu Energy (Fictional)"

# Non-colliding synthetic NZ Electricity Authority participant codes
LOSING_TRADERS: Tuple[str, ...] = ("ZTR1", "ZTR2", "ZTR3", "ZTR4")
MEPS: Tuple[str, ...] = ("ZMP1", "ZMP2", "ZMP3")
DISTRIBUTORS: Tuple[str, ...] = ("ZDN1", "ZDN2", "ZDN3", "ZDN4")
ICP_REGION_TAGS: Tuple[str, ...] = ("Z1", "Z2", "Z3", "Z4")

# Guard list: real NZ electricity market names/codes must never appear in synthetic CSVs
FORBIDDEN_REAL_ENTITIES: Tuple[str, ...] = (
    "mercury",
    "meridian",
    "genesis",
    "contact energy",
    "octopus energy",
    "powershop",
    "flick electric",
    "electric kiwi",
    "trustpower",
    "nova energy",
    "vector",
    "powerco",
    "orion",
    "unison",
    "transpower",
    "bluecurrent",
    "intellihub",
)


@dataclass(frozen=True)
class PrioritySpec:
    priority_id: str
    priority_label: str
    priority_rank: int
    first_response_minutes: int
    resolution_target_minutes: int
    can_pause: int  # 0 or 1


PRIORITIES: Tuple[PrioritySpec, ...] = (
    PrioritySpec("P1", "P1 - Critical", 1, 60, 240, 0),
    PrioritySpec("P2", "P2 - High", 2, 120, 480, 1),
    PrioritySpec("P3", "P3 - Medium", 3, 240, 1440, 1),
    PrioritySpec("P4", "P4 - Low", 4, 480, 4320, 1),
)

PRIORITY_BY_ID: Dict[str, PrioritySpec] = {p.priority_id: p for p in PRIORITIES}


@dataclass(frozen=True)
class GroupSpec:
    group_id: str
    group_name: str
    support_tier: str  # L1, L2, L3
    tier_rank: int
    domain_focus: str


GROUPS: Tuple[GroupSpec, ...] = (
    GroupSpec("GRP-L1-DESK", "L1 Customer Service Desk", "L1", 1, "Portal & General"),
    GroupSpec("GRP-L1-CARE", "L1 Customer Care (Access & Self-Read)", "L1", 1, "Meter Access"),
    GroupSpec("GRP-L2-SW", "L2 Registry & Switching Operations", "L2", 2, "ICP Switching"),
    GroupSpec("GRP-L2-BILL", "L2 Billing Exceptions & Revenue Assurance", "L2", 2, "Billing & Rating"),
    GroupSpec("GRP-L2-MTR", "L2 Metering & Data Operations", "L2", 2, "AMI / HHR Reads"),
    GroupSpec("GRP-L2-PAY", "L2 Payments & Account Reconciliation", "L2", 2, "Payments & Dunning"),
    GroupSpec("GRP-L2-IMP", "L2 Implementation & Tariff Configuration", "L2", 2, "Solar & Tariffs"),
    GroupSpec("GRP-L2-DIG", "L2 Application Support (Digital & CRM)", "L2", 2, "Portal Sync"),
    GroupSpec("GRP-L3-INT", "L3 Integration Engineering (Registry Gateway)", "L3", 3, "Registry SFTP"),
    GroupSpec("GRP-L3-BILL", "L3 Billing & Rating Engine Engineering", "L3", 3, "Rating Engine"),
    GroupSpec("GRP-L3-PAY", "L3 Payments & Gateway Engineering", "L3", 3, "Bank Parser"),
    GroupSpec("GRP-L3-DIG", "L3 Digital Platform & Identity Engineering", "L3", 3, "SSO & Identity"),
)

GROUP_BY_ID: Dict[str, GroupSpec] = {g.group_id: g for g in GROUPS}


@dataclass(frozen=True)
class RuleSpec:
    rule_id: str
    rule_order: int
    rule_name: str
    category: str
    category_label: str
    default_priority: str
    default_tier: str
    primary_kb: str
    # Generator simulation parameters
    weight: float
    priority_dist: Tuple[Tuple[str, float], ...]
    l2_group_id: str
    l1_group_id: str | None
    l3_group_id: str | None
    l1_intake_prob: float
    l3_escalation_prob: float
    pause_prob: float
    reopen_prob: float
    mdc_eligible: bool
    disc_risk_prob: float
    counterparty_pool: str  # TRADER, MEP, DISTRIBUTOR, INTERNAL


RULES: Tuple[RuleSpec, ...] = (
    RuleSpec(
        rule_id="RULE-001",
        rule_order=10,
        rule_name="Registry SFTP Batch Failure / Rejected Switch File",
        category="REGISTRY_INTEGRATION",
        category_label="Registry Integration",
        default_priority="P2",
        default_tier="L3",
        primary_kb="KB-102",
        weight=0.065,
        priority_dist=(("P1", 0.35), ("P2", 0.65)),
        l2_group_id="GRP-L2-SW",
        l1_group_id=None,
        l3_group_id="GRP-L3-INT",
        l1_intake_prob=0.10,
        l3_escalation_prob=0.88,
        pause_prob=0.15,
        reopen_prob=0.09,
        mdc_eligible=True,
        disc_risk_prob=0.05,
        counterparty_pool="TRADER",
    ),
    RuleSpec(
        rule_id="RULE-002",
        rule_order=20,
        rule_name="ICP Switch Stuck Past Schedule 11.3 Window",
        category="ICP_SWITCHING",
        category_label="ICP Switching",
        default_priority="P3",
        default_tier="L2",
        primary_kb="KB-101",
        weight=0.155,
        priority_dist=(("P2", 0.28), ("P3", 0.72)),
        l2_group_id="GRP-L2-SW",
        l1_group_id="GRP-L1-DESK",
        l3_group_id="GRP-L3-INT",
        l1_intake_prob=0.42,
        l3_escalation_prob=0.08,
        pause_prob=0.45,
        reopen_prob=0.07,
        mdc_eligible=True,
        disc_risk_prob=0.08,
        counterparty_pool="TRADER",
    ),
    RuleSpec(
        rule_id="RULE-003",
        rule_order=30,
        rule_name="Post-Switch Read Dispute (RR / AC)",
        category="ICP_SWITCHING",
        category_label="ICP Switching",
        default_priority="P3",
        default_tier="L2",
        primary_kb="KB-103",
        weight=0.115,
        priority_dist=(("P2", 0.30), ("P3", 0.70)),
        l2_group_id="GRP-L2-SW",
        l1_group_id="GRP-L1-DESK",
        l3_group_id=None,
        l1_intake_prob=0.50,
        l3_escalation_prob=0.0,
        pause_prob=0.40,
        reopen_prob=0.08,
        mdc_eligible=False,
        disc_risk_prob=0.05,
        counterparty_pool="TRADER",
    ),
    RuleSpec(
        rule_id="RULE-004",
        rule_order=40,
        rule_name="Billing Anomaly - Rollover, Multiplier or Spike",
        category="BILLING_RATING",
        category_label="Billing & Rating",
        default_priority="P2",
        default_tier="L2",
        primary_kb="KB-105",
        weight=0.130,
        priority_dist=(("P1", 0.14), ("P2", 0.66), ("P3", 0.20)),
        l2_group_id="GRP-L2-BILL",
        l1_group_id="GRP-L1-DESK",
        l3_group_id="GRP-L3-BILL",
        l1_intake_prob=0.45,
        l3_escalation_prob=0.22,
        pause_prob=0.18,
        reopen_prob=0.11,
        mdc_eligible=True,
        disc_risk_prob=0.14,
        counterparty_pool="INTERNAL",
    ),
    RuleSpec(
        rule_id="RULE-005",
        rule_order=50,
        rule_name="Billing Anomaly - Duplicate Charge / Overlapping Period",
        category="BILLING_RATING",
        category_label="Billing & Rating",
        default_priority="P3",
        default_tier="L2",
        primary_kb="KB-105",
        weight=0.075,
        priority_dist=(("P2", 0.32), ("P3", 0.68)),
        l2_group_id="GRP-L2-BILL",
        l1_group_id="GRP-L1-DESK",
        l3_group_id="GRP-L3-BILL",
        l1_intake_prob=0.55,
        l3_escalation_prob=0.08,
        pause_prob=0.12,
        reopen_prob=0.06,
        mdc_eligible=False,
        disc_risk_prob=0.06,
        counterparty_pool="INTERNAL",
    ),
    RuleSpec(
        rule_id="RULE-006",
        rule_order=60,
        rule_name="Missing AMI / HHR Interval Reads (MEP Comms Fault)",
        category="METERING_READS",
        category_label="Metering & Reads",
        default_priority="P3",
        default_tier="L2",
        primary_kb="KB-104",
        weight=0.135,
        priority_dist=(("P2", 0.26), ("P3", 0.74)),
        l2_group_id="GRP-L2-MTR",
        l1_group_id="GRP-L1-CARE",
        l3_group_id=None,
        l1_intake_prob=0.35,
        l3_escalation_prob=0.0,
        pause_prob=0.52,
        reopen_prob=0.09,
        mdc_eligible=False,
        disc_risk_prob=0.03,
        counterparty_pool="MEP",
    ),
    RuleSpec(
        rule_id="RULE-007",
        rule_order=70,
        rule_name="Stale Estimated Reads - Legacy NHH Physical Access",
        category="METERING_READS",
        category_label="Metering & Reads",
        default_priority="P4",
        default_tier="L1",
        primary_kb="KB-104",
        weight=0.080,
        priority_dist=(("P3", 0.28), ("P4", 0.72)),
        l2_group_id="GRP-L2-MTR",
        l1_group_id="GRP-L1-CARE",
        l3_group_id=None,
        l1_intake_prob=1.0,
        l3_escalation_prob=0.0,
        pause_prob=0.38,
        reopen_prob=0.05,
        mdc_eligible=False,
        disc_risk_prob=0.02,
        counterparty_pool="MEP",
    ),
    RuleSpec(
        rule_id="RULE-008",
        rule_order=80,
        rule_name="Solar / Distributed Generation Export Tariff Unmapped",
        category="SOLAR_DG_TARIFF",
        category_label="Solar & DG Tariff",
        default_priority="P3",
        default_tier="L2",
        primary_kb="KB-106",
        weight=0.055,
        priority_dist=(("P2", 0.12), ("P3", 0.88)),
        l2_group_id="GRP-L2-IMP",
        l1_group_id="GRP-L1-DESK",
        l3_group_id=None,
        l1_intake_prob=0.55,
        l3_escalation_prob=0.0,
        pause_prob=0.25,
        reopen_prob=0.05,
        mdc_eligible=False,
        disc_risk_prob=0.01,
        counterparty_pool="DISTRIBUTOR",
    ),
    RuleSpec(
        rule_id="RULE-009",
        rule_order=90,
        rule_name="Direct Debit / Payment Allocation Failure",
        category="PAYMENTS_RECONCILIATION",
        category_label="Payments & Reconciliation",
        default_priority="P3",
        default_tier="L2",
        primary_kb="KB-105",
        weight=0.085,
        priority_dist=(("P1", 0.10), ("P2", 0.38), ("P3", 0.52)),
        l2_group_id="GRP-L2-PAY",
        l1_group_id="GRP-L1-DESK",
        l3_group_id="GRP-L3-PAY",
        l1_intake_prob=0.52,
        l3_escalation_prob=0.16,
        pause_prob=0.14,
        reopen_prob=0.07,
        mdc_eligible=True,
        disc_risk_prob=0.22,
        counterparty_pool="INTERNAL",
    ),
    RuleSpec(
        rule_id="RULE-010",
        rule_order=100,
        rule_name="Customer Portal Auth / ICP Unlinked / SSO",
        category="CUSTOMER_PORTAL",
        category_label="Customer Portal",
        default_priority="P4",
        default_tier="L1",
        primary_kb="KB-106",
        weight=0.065,
        priority_dist=(("P1", 0.08), ("P3", 0.34), ("P4", 0.58)),
        l2_group_id="GRP-L2-DIG",
        l1_group_id="GRP-L1-DESK",
        l3_group_id="GRP-L3-DIG",
        l1_intake_prob=0.92,
        l3_escalation_prob=0.08,
        pause_prob=0.05,
        reopen_prob=0.04,
        mdc_eligible=False,
        disc_risk_prob=0.0,
        counterparty_pool="INTERNAL",
    ),
    RuleSpec(
        rule_id="RULE-999",
        rule_order=999,
        rule_name="Unclassified Fallback - Manual L2 Investigation",
        category="UNCLASSIFIED",
        category_label="Unclassified / Manual Triage",
        default_priority="P3",
        default_tier="L2",
        primary_kb="KB-101",
        weight=0.040,
        priority_dist=(("P2", 0.15), ("P3", 0.85)),
        l2_group_id="GRP-L2-BILL",
        l1_group_id="GRP-L1-DESK",
        l3_group_id=None,
        l1_intake_prob=0.65,
        l3_escalation_prob=0.0,
        pause_prob=0.20,
        reopen_prob=0.12,
        mdc_eligible=False,
        disc_risk_prob=0.04,
        counterparty_pool="INTERNAL",
    ),
)

RULE_BY_ID: Dict[str, RuleSpec] = {r.rule_id: r for r in RULES}

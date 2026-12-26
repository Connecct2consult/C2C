"""Metric definitions catalogue (Phase 3 step 7, backlog E9-4).

Every number the app shows is listed here with what it means, how it is calculated and where it
comes from (spec Part 4.3: "every displayed metric must have a defined data source"; Part 11: "all
metrics must be calculated from real database records and have clearly defined calculation
rules"). The status lists in the formulas are the same constants the API counts with, so the text
cannot drift from the code. tests/test_unit.py checks that every number field of the dashboard
and report responses is covered by an entry (`fields`), and that every entry points at a real field.
"""

from typing import Literal

from pydantic import BaseModel

from c2c_api.modules.business.router import DUE_LIMIT, DUE_WINDOW_DAYS, OPEN_DELIVERABLE, OPEN_PROJECT, OPEN_REQUEST
from c2c_api.modules.reports.router import FINISHED_DELIVERABLE, FINISHED_PROJECT, LIST_LIMIT, MAX_DAYS
from c2c_api.modules.sales.router import OPEN_STAGES

Area = Literal["company", "reports", "credits", "staff", "admin"]


class Metric(BaseModel):
    id: str
    area: Area
    name: str
    meaning: str
    formula: str
    source: str
    period: str | None = None
    shown_on: str
    fields: list[str]  # "<response model>.<field>" this metric fills (used by the coverage test)


def _list(values: tuple[str, ...]) -> str:
    return ", ".join(v.replace("_", " ") for v in values)


UTC_NOTE = "Days are calendar days in UTC."
COMPANY = "/app/orgs/{organisation}"
REPORT = "/app/orgs/{organisation}/reports/{report}"
CREDITS = "/app/orgs/{organisation}/credits"
STAFF = "/app/platform"
SALES = "/app/platform/sales"
ADMIN = "/app/platform/admin"

CATALOGUE: list[Metric] = [
    # ---------- company overview (each organisation sees only its own records) ----------
    Metric(
        id="company.active_clients",
        area="company",
        name="Active clients",
        meaning="Clients you are currently working with.",
        formula="Number of the organisation's clients whose status is active.",
        source="c2c.clients (status)",
        shown_on=COMPANY,
        fields=["BusinessSummary.clients"],
    ),
    Metric(
        id="company.open_projects",
        area="company",
        name="Open projects",
        meaning="Projects that are not finished or cancelled.",
        formula=f"Number of the organisation's projects whose status is {_list(OPEN_PROJECT)}.",
        source="c2c.projects (status)",
        shown_on=COMPANY,
        fields=["BusinessSummary.projects"],
    ),
    Metric(
        id="company.open_requests",
        area="company",
        name="Open service requests",
        meaning="Requests that still need work.",
        formula=f"Number of the organisation's service requests whose status is {_list(OPEN_REQUEST)}.",
        source="c2c.service_requests (status)",
        shown_on=COMPANY,
        fields=["BusinessSummary.service_requests"],
    ),
    Metric(
        id="company.open_deliverables",
        area="company",
        name="Deliverables in progress",
        meaning="Deliverables not yet handed over.",
        formula=f"Number of the organisation's deliverables whose status is {_list(OPEN_DELIVERABLE)}.",
        source="c2c.deliverables (status)",
        shown_on=COMPANY,
        fields=["BusinessSummary.deliverables"],
    ),
    Metric(
        id="company.due_soon",
        area="company",
        name="Overdue or due soon",
        meaning="Unfinished work with a due date that has passed or is close.",
        formula=(
            f"Projects with status {_list(OPEN_PROJECT)} and deliverables with status {_list(OPEN_DELIVERABLE)} "
            f"whose due date is on or before today + {DUE_WINDOW_DAYS} days, earliest first, at most {DUE_LIMIT}. "
            "Days overdue or left = due date minus today."
        ),
        source="c2c.projects, c2c.deliverables (status, due_date)",
        period=f"Today and the next {DUE_WINDOW_DAYS} days, plus anything already overdue. {UTC_NOTE}",
        shown_on=COMPANY,
        fields=["BusinessDashboard.due", "BusinessDashboard.due_window_days"],
    ),
    Metric(
        id="company.latest_requests",
        area="company",
        name="Latest open requests",
        meaning="The open service requests that changed most recently.",
        formula=f"Service requests with status {_list(OPEN_REQUEST)}, most recently changed first, at most 5.",
        source="c2c.service_requests (status, updated_at)",
        shown_on=COMPANY,
        fields=["BusinessDashboard.open_requests"],
    ),
    Metric(
        id="company.team",
        area="company",
        name="Team size",
        meaning="People who can sign in to this organisation.",
        formula="Number of the organisation's members whose membership status is active.",
        source="c2c.organization_members (status)",
        shown_on=COMPANY,
        fields=[],
    ),
    Metric(
        id="company.approvals_waiting",
        area="company",
        name="Actions waiting for your approval",
        meaning="Actions your AI employees prepared that wait for you to approve or reject them.",
        formula=(
            "Number of the organisation's approval requests whose status is pending, shown to people who may "
            "decide them; up to 200, shown as 200+ beyond that."
        ),
        source="c2c.approval_requests (status)",
        shown_on=COMPANY,
        fields=[],
    ),
    # ---------- saved reports (a snapshot made once; never recalculated) ----------
    Metric(
        id="reports.created",
        area="reports",
        name="Added in the period",
        meaning="New clients, projects, service requests and deliverables recorded during the period.",
        formula="For each kind: number of the organisation's records whose creation time falls in the period.",
        source="c2c.clients, c2c.projects, c2c.service_requests, c2c.deliverables (created_at)",
        period=f"From the first day 00:00 to the end of the last day, at most {MAX_DAYS} days. {UTC_NOTE}",
        shown_on=REPORT,
        fields=[
            "ReportMetrics.clients_created",
            "ReportMetrics.projects_created",
            "ReportMetrics.requests_created",
            "ReportMetrics.deliverables_created",
            "ReportLists.clients_created",
            "ReportLists.projects_created",
            "ReportLists.requests_created",
            "ReportLists.deliverables_created",
        ],
    ),
    Metric(
        id="reports.requests_breakdown",
        area="reports",
        name="Requests by category and priority",
        meaning="What kind of help was asked for during the period, and how urgent it was.",
        formula="Service requests created in the period, counted by category and by priority.",
        source="c2c.service_requests (created_at, category, priority)",
        period=UTC_NOTE,
        shown_on=REPORT,
        fields=["ReportMetrics.requests_by_category", "ReportMetrics.requests_by_priority"],
    ),
    Metric(
        id="reports.due",
        area="reports",
        name="Due in the period",
        meaning="Work that was planned to finish during the period, and how much of it is finished.",
        formula=(
            "Projects and deliverables whose due date falls in the period. Finished = projects with status "
            f"{_list(FINISHED_PROJECT)}, deliverables with status {_list(FINISHED_DELIVERABLE)}, at the moment "
            "the report was made."
        ),
        source="c2c.projects, c2c.deliverables (due_date, status)",
        period=UTC_NOTE,
        shown_on=REPORT,
        fields=[
            "ReportMetrics.projects_due",
            "ReportMetrics.projects_due_finished",
            "ReportMetrics.deliverables_due",
            "ReportMetrics.deliverables_due_finished",
            "ReportLists.due_in_period",
        ],
    ),
    Metric(
        id="reports.on_time",
        area="reports",
        name="Finished on time",
        meaning="Of the work due in the period that is finished, how much was finished by its due date.",
        formula=(
            "Projects and deliverables due in the period and finished when the report was made. On time = "
            "finished on or before the due date (UTC day); late = after it. The day is kept from the moment "
            "the status becomes finished; work finished before C2C kept that day is "
            "counted as 'day not known', never guessed. Reports made before then do not have these numbers."
        ),
        source="c2c.projects, c2c.deliverables (due_date, status, completed_at)",
        period=UTC_NOTE,
        shown_on=REPORT,
        fields=[
            "ReportMetrics.projects_due_on_time",
            "ReportMetrics.projects_due_late",
            "ReportMetrics.deliverables_due_on_time",
            "ReportMetrics.deliverables_due_late",
            "ReportMetrics.due_finished_day_unknown",
        ],
    ),
    Metric(
        id="reports.overdue",
        area="reports",
        name="Overdue when the report was made",
        meaning="Unfinished work whose due date had already passed.",
        formula=(
            f"Projects with status {_list(OPEN_PROJECT)} plus deliverables with status {_list(OPEN_DELIVERABLE)} "
            "whose due date is before the day the report was made (whatever the period)."
        ),
        source="c2c.projects, c2c.deliverables (due_date, status)",
        period=UTC_NOTE,
        shown_on=REPORT,
        fields=["ReportMetrics.overdue_open", "ReportLists.overdue_open"],
    ),
    Metric(
        id="reports.status_now",
        area="reports",
        name="Status when the report was made",
        meaning="All of the organisation's records by status on the day the report was made.",
        formula="Number of records of each kind, by status, over all time (the same counts as the overview).",
        source="c2c.clients, c2c.projects, c2c.service_requests, c2c.deliverables (status)",
        shown_on=REPORT,
        fields=["ReportMetrics.status_now"],
    ),
    Metric(
        id="reports.lists",
        area="reports",
        name="Records behind the numbers",
        meaning="Each list names the records a number counts and links to them.",
        formula=(
            f"Up to {LIST_LIMIT} records per list; the report says when a list was cut, and the counts always "
            "include every record. A record deleted later stays in the report but its link no longer opens."
        ),
        source="The same tables as the numbers (ids, names, status, dates)",
        shown_on=REPORT,
        fields=["ReportContent.truncated"],
    ),
    # ---------- C2C staff overview (needs two-factor sign-in and a staff permission) ----------
    Metric(
        id="staff.active_organisations",
        area="staff",
        name="Customer organisations",
        meaning="Organisations using the platform.",
        formula="Number of organisations not deleted.",
        source="c2c.organizations (deleted_at), through c2c.platform_org_directory()",
        shown_on=STAFF,
        fields=["CustomerStats.active_organisations"],
    ),
    Metric(
        id="staff.active_members",
        area="staff",
        name="People in customer organisations",
        meaning="Memberships across all active organisations.",
        formula="Sum of the member counts of organisations not deleted (a person in two organisations counts twice).",
        source="c2c.organization_members, through c2c.platform_org_directory()",
        shown_on=STAFF,
        fields=["CustomerStats.active_members"],
    ),
    Metric(
        id="staff.new_organisations",
        area="staff",
        name="New organisations",
        meaning="Organisations created recently, compared with the 30 days before.",
        formula="Organisations created in the last 30 days; the comparison counts those created 30 to 60 days ago.",
        source="c2c.organizations (created_at)",
        period="Rolling 30-day windows ending now.",
        shown_on=STAFF,
        fields=["CustomerStats.new_last_30_days", "CustomerStats.new_previous_30_days"],
    ),
    Metric(
        id="staff.closed_organisations",
        area="staff",
        name="Closed organisations",
        meaning="Organisations deleted recently.",
        formula="Organisations whose deletion time is within the last 30 days.",
        source="c2c.organizations (deleted_at)",
        period="Rolling 30 days ending now.",
        shown_on=STAFF,
        fields=["CustomerStats.closed_last_30_days"],
    ),
    Metric(
        id="staff.enquiries",
        area="staff",
        name="Website enquiries",
        meaning="Contact and booking enquiries from the website, compared with the 30 days before.",
        formula=(
            "Website enquiries received in the last 30 days (also split by kind); the comparison counts "
            "those received 30 to 60 days ago."
        ),
        source="c2c.website_enquiries (created_at, kind), through c2c.platform_enquiry_counts()",
        period="Rolling 30-day windows ending now.",
        shown_on=STAFF,
        fields=["EnquiryStats.last_30_days", "EnquiryStats.previous_30_days", "EnquiryStats.by_kind_last_30_days"],
    ),
    Metric(
        id="staff.enquiries_awaiting",
        area="staff",
        name="Enquiries awaiting a reply",
        meaning="Enquiries nobody has handled yet.",
        formula="Website enquiries whose status is still new, over all time.",
        source="c2c.website_enquiries (status)",
        shown_on=STAFF,
        fields=["EnquiryStats.awaiting_reply"],
    ),
    Metric(
        id="staff.ai_requests",
        area="staff",
        name="AI requests and credits used",
        meaning="How much the companies' AI employees were asked to do, and the credits that work used.",
        formula=(
            "AI requests made in the window, over all companies and whatever their status now; completed and "
            "failed count those whose status is now completed or failed. Credits used = the credits charged to "
            "those requests."
        ),
        source="c2c.tasks (created_at, status, credits) through c2c.platform_ai_summary",
        period="The last 30 days, and the 30 days before for comparison. " + UTC_NOTE,
        shown_on=STAFF,
        fields=["AiPeriod.requests", "AiPeriod.completed", "AiPeriod.failed", "AiPeriod.credits"],
    ),
    Metric(
        id="staff.ai_success",
        area="staff",
        name="Finished successfully",
        meaning="Of the AI requests that finished, the share that ended with an answer.",
        formula=(
            "Completed / (completed + failed), for requests made in the last 30 days. Requests still waiting, "
            "running or asking a question are left out. Shown as none when no request has finished."
        ),
        source="c2c.tasks (status) through c2c.platform_ai_summary",
        period="The last 30 days. " + UTC_NOTE,
        shown_on=STAFF,
        fields=["AiStats.success_rate"],
    ),
    Metric(
        id="staff.ai_credits_per_completed",
        area="staff",
        name="Credits per completed request",
        meaning="What one finished piece of AI work costs in credits, on average.",
        formula=(
            "Credits used by all requests made in the last 30 days / the number of those that completed. "
            "Shown as none when none completed. In credits, not money: card payments arrive in Phase 8."
        ),
        source="c2c.tasks (status, credits) through c2c.platform_ai_summary",
        period="The last 30 days. " + UTC_NOTE,
        shown_on=STAFF,
        fields=["AiStats.credits_per_completed"],
    ),
    Metric(
        id="staff.approvals_waiting",
        area="staff",
        name="Approvals waiting for a decision",
        meaning="Actions AI employees prepared that a person at the company still has to approve or reject.",
        formula=(
            "Approval requests whose status is pending, over all companies; waiting over 2 days = those made "
            "more than 48 hours ago; companies = how many different companies they belong to; oldest = when "
            "the longest-waiting one was made."
        ),
        source="c2c.approval_requests (status, created_at, org_id) through c2c.platform_approval_summary",
        shown_on=STAFF,
        fields=[
            "ApprovalStats.pending",
            "ApprovalStats.pending_over_2_days",
            "ApprovalStats.companies",
            "ApprovalStats.oldest_pending_at",
        ],
    ),
    Metric(
        id="sales.by_stage",
        area="staff",
        name="Leads by stage and source",
        meaning="Every sales lead, grouped by where it is in the pipeline and where it came from.",
        formula="Number of sales leads in each stage, and in each source, over all time.",
        source="c2c.sales_leads (stage, source)",
        shown_on=f"{STAFF}, {SALES}",
        fields=["PipelineSummary.by_stage", "PipelineSummary.by_source"],
    ),
    Metric(
        id="sales.open_leads",
        area="staff",
        name="Open leads",
        meaning="Leads still being worked on.",
        formula=f"Number of sales leads whose stage is {_list(OPEN_STAGES)}.",
        source="c2c.sales_leads (stage)",
        shown_on=STAFF,
        fields=["PipelineSummary.open_leads"],
    ),
    Metric(
        id="sales.open_value",
        area="staff",
        name="Open pipeline value",
        meaning="What open leads could be worth if won, as estimated by staff.",
        formula=(
            f"Sum of the estimated value of leads whose stage is {_list(OPEN_STAGES)}, one total per currency. "
            "Currencies are never converted or added together; leads without an estimate are left out."
        ),
        source="c2c.sales_leads (estimated_value, currency, stage)",
        shown_on=STAFF,
        fields=["PipelineSummary.open_value"],
    ),
    Metric(
        id="sales.conversion",
        area="staff",
        name="Win rate",
        meaning="Of the leads that were decided, the share that were won.",
        formula=(
            "won ÷ (won + lost), counting leads closed in the window; shown as 'none yet' when nothing was decided."
        ),
        source="c2c.sales_leads (stage, closed_at)",
        period="Last 90 days (rolling) and all time.",
        shown_on=STAFF,
        fields=["PipelineSummary.conversion_last_90_days", "PipelineSummary.conversion_all_time"],
    ),
    Metric(
        id="sales.new_leads",
        area="staff",
        name="New leads",
        meaning="Leads added recently, compared with the 30 days before.",
        formula="Leads created in the last 30 days; the comparison counts those created 30 to 60 days ago.",
        source="c2c.sales_leads (created_at)",
        period="Rolling 30-day windows ending now.",
        shown_on=STAFF,
        fields=["PipelineSummary.new_last_30_days", "PipelineSummary.new_previous_30_days"],
    ),
    Metric(
        id="sales.follow_ups",
        area="staff",
        name="Follow-ups",
        meaning="Open leads whose next follow-up date has passed or is coming up.",
        formula=(
            f"Leads with stage {_list(OPEN_STAGES)} whose next follow-up date is before today (overdue), "
            "or from today to today + 7 days (next 7 days)."
        ),
        source="c2c.sales_leads (next_follow_up, stage)",
        period=UTC_NOTE,
        shown_on=STAFF,
        fields=["PipelineSummary.follow_ups_overdue", "PipelineSummary.follow_ups_next_7_days"],
    ),
    # ---------- admin: system health ----------
    Metric(
        id="admin.users",
        area="admin",
        name="User accounts",
        meaning="People with an account.",
        formula="Number of user accounts not deleted.",
        source="c2c.users (deleted_at), through c2c.platform_system_status()",
        shown_on=ADMIN,
        fields=["SystemHealth.users"],
    ),
    Metric(
        id="admin.organisations",
        area="admin",
        name="Organisations",
        meaning="Organisations on the platform.",
        formula="Number of organisations not deleted.",
        source="c2c.organizations (deleted_at), through c2c.platform_system_status()",
        shown_on=ADMIN,
        fields=["SystemHealth.organisations"],
    ),
    Metric(
        id="admin.credit_check",
        area="admin",
        name="Credit balances",
        meaning="Whether every company's credit balance equals what its credit history adds up to.",
        formula="Balance = credits given and adjusted, minus credits charged or ended. Set aside = "
        "reserved, minus released. Every company where either differs is listed.",
        source="c2c.credit_wallets against c2c.credit_transactions, through c2c.platform_credit_check()",
        shown_on=ADMIN,
        fields=["SystemHealth.credit_mismatches"],
    ),
    Metric(
        id="admin.support_grants",
        area="admin",
        name="Open support access",
        meaning="Times a customer has let C2C support read their records, still running now.",
        formula="Support grants not ended early whose end time is in the future.",
        source="c2c.support_grants (revoked_at, expires_at)",
        shown_on=ADMIN,
        fields=["SystemHealth.active_support_grants"],
    ),
    Metric(
        id="admin.audit_24h",
        area="admin",
        name="Audit entries in 24 hours",
        meaning="How many recorded actions happened recently.",
        formula="Audit log entries created in the last 24 hours.",
        source="c2c.audit_logs (created_at)",
        period="Rolling 24 hours ending now.",
        shown_on=ADMIN,
        fields=["SystemHealth.audit_entries_24h"],
    ),
    Metric(
        id="admin.checks",
        area="admin",
        name="Service checks",
        meaning="Whether the database and Redis answer, and how fast.",
        formula=(
            "Each check sends one small request when the page loads and measures the time to answer in "
            "milliseconds; 'not configured' means the service is not set up in this environment."
        ),
        source="A live query to the database; a ping to Redis",
        shown_on=ADMIN,
        fields=["SystemHealth.checks"],
    ),
    # ---------- credits and AI use (each organisation sees only its own; billing viewers) ----------
    Metric(
        id="credits.balance",
        area="credits",
        name="Balance, set aside and available",
        meaning=(
            "Balance: the AI credits the organisation owns. Set aside: credits held for requests that "
            "are still running. Available: what a new request can use."
        ),
        formula=(
            "Balance = every credit given or corrected minus every charge for finished work and minus unused "
            "plan credits that ended. Set aside = "
            "credits reserved when a request starts, freed when it ends. Available = balance minus set aside."
        ),
        source="c2c.credit_wallets (balance, reserved), kept in step with c2c.credit_transactions",
        shown_on=CREDITS,
        fields=["CreditsOut.balance", "CreditsOut.reserved", "CreditsOut.available"],
    ),
    Metric(
        id="credits.use",
        area="credits",
        name="AI work and credits charged",
        meaning=(
            "Each time an AI employee works on a step of a request, one piece of work is recorded, "
            "and one that did not finish is counted as not finished. Credits charged are what was "
            "really taken from your balance for requests."
        ),
        formula=(
            "Pieces of work = number of usage records; not finished = records whose outcome is not ok; "
            "tokens and units = sums of what the AI provider reported. Credits charged = sum of the "
            "charges in the credit history, in total and per day. Charges are made per request, so "
            "they are not split by AI employee. They follow the work done (the provider's units and "
            "tools used), never a flat price per question."
        ),
        source="c2c.usage_records (prompt and answer text are never stored there); c2c.credit_transactions (charges)",
        period=f"The last 30 days up to now. {UTC_NOTE}",
        shown_on=CREDITS,
        fields=[
            "UsageOut.charged",
            "DayCharge.credits",
            "UsageTotals.calls",
            "UsageTotals.failed_calls",
            "UsageTotals.input_tokens",
            "UsageTotals.output_tokens",
            "UsageTotals.units",
            "UsageTotals.credits",
            "UsageGroup.calls",
            "UsageGroup.failed_calls",
            "UsageGroup.input_tokens",
            "UsageGroup.output_tokens",
            "UsageGroup.units",
            "UsageGroup.credits",
        ],
    ),
]


def by_id() -> dict[str, Metric]:
    return {m.id: m for m in CATALOGUE}

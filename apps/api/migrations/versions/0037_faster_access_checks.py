"""The access rules ask "may this person see this company's records?" once per request, not per row.

Revision ID: 0037_faster_access_checks
Revises: 0036_founder_ai_figures
Create Date: 2026-12-26

The speed check (``tests/load``, backlog E13-1) showed that reading 10,000 records took half a
second, nearly all of it spent asking the same question once for every row. Each of these rules
already says ``org_id = c2c.current_org_id()``, so the permission can be asked for the current
company instead of for each row's company: the answer is the same. Written as ``(SELECT ...)``,
PostgreSQL works it out once per query. The staff rules on sales leads do not depend on the row at
all.

What applying it does (upgrade):

* ``ALTER POLICY`` on 16 existing read (SELECT) rules. Only how the rule is written changes. Who
  may see what stays the same.
* No table, column or row is changed. No DROP, DELETE, UPDATE or TRUNCATE.
* Rules for adding, changing and deleting are not touched.

Undo (downgrade): puts back the earlier wording of the same 16 rules.
"""

from alembic import op

revision = "0037_faster_access_checks"
down_revision = "0036_founder_ai_figures"
branch_labels = None
depends_on = None

UP = r"""
ALTER POLICY clients_select ON c2c.clients USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'business.read')));
ALTER POLICY projects_select ON c2c.projects USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'business.read')));
ALTER POLICY service_requests_select ON c2c.service_requests USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'business.read')));
ALTER POLICY deliverables_select ON c2c.deliverables USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'business.read')));
ALTER POLICY business_reports_select ON c2c.business_reports USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'business.read')));

ALTER POLICY clients_support_select ON c2c.clients USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_support_access(c2c.current_org_id())));
ALTER POLICY projects_support_select ON c2c.projects USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_support_access(c2c.current_org_id())));
ALTER POLICY service_requests_support_select ON c2c.service_requests USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_support_access(c2c.current_org_id())));
ALTER POLICY deliverables_support_select ON c2c.deliverables USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_support_access(c2c.current_org_id())));

ALTER POLICY approval_requests_select ON c2c.approval_requests USING (org_id = c2c.current_org_id()
  AND (requested_by = c2c.current_user_id()
       OR (SELECT c2c.has_org_permission(c2c.current_org_id(), 'approvals.decide'))));
ALTER POLICY audit_select ON c2c.audit_logs USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'audit.read')));
ALTER POLICY credit_transactions_select ON c2c.credit_transactions USING (org_id = c2c.current_org_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'billing.read')));
ALTER POLICY tasks_select ON c2c.tasks USING (org_id = c2c.current_org_id()
  AND created_by = c2c.current_user_id()
  AND (SELECT c2c.has_org_permission(c2c.current_org_id(), 'tasks.read')));
ALTER POLICY usage_records_select ON c2c.usage_records USING (org_id = c2c.current_org_id()
  AND ((SELECT c2c.has_org_permission(c2c.current_org_id(), 'billing.read'))
       OR EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = usage_records.task_id)));

ALTER POLICY sales_leads_select ON c2c.sales_leads
  USING ((SELECT c2c.has_platform_permission('platform.sales.read')));
ALTER POLICY sales_activities_select ON c2c.sales_activities
  USING ((SELECT c2c.has_platform_permission('platform.sales.read')));
"""

DOWN = r"""
ALTER POLICY clients_select ON c2c.clients USING (org_id = c2c.current_org_id()
  AND c2c.has_org_permission(org_id, 'business.read'));
ALTER POLICY projects_select ON c2c.projects USING (org_id = c2c.current_org_id()
  AND c2c.has_org_permission(org_id, 'business.read'));
ALTER POLICY service_requests_select ON c2c.service_requests USING (org_id = c2c.current_org_id()
  AND c2c.has_org_permission(org_id, 'business.read'));
ALTER POLICY deliverables_select ON c2c.deliverables USING (org_id = c2c.current_org_id()
  AND c2c.has_org_permission(org_id, 'business.read'));
ALTER POLICY business_reports_select ON c2c.business_reports USING (org_id = c2c.current_org_id()
  AND c2c.has_org_permission(org_id, 'business.read'));

ALTER POLICY clients_support_select ON c2c.clients USING (org_id = c2c.current_org_id()
  AND c2c.has_support_access(org_id));
ALTER POLICY projects_support_select ON c2c.projects USING (org_id = c2c.current_org_id()
  AND c2c.has_support_access(org_id));
ALTER POLICY service_requests_support_select ON c2c.service_requests USING (org_id = c2c.current_org_id()
  AND c2c.has_support_access(org_id));
ALTER POLICY deliverables_support_select ON c2c.deliverables USING (org_id = c2c.current_org_id()
  AND c2c.has_support_access(org_id));

ALTER POLICY approval_requests_select ON c2c.approval_requests USING (org_id = c2c.current_org_id()
  AND (requested_by = c2c.current_user_id() OR c2c.has_org_permission(org_id, 'approvals.decide')));
ALTER POLICY audit_select ON c2c.audit_logs USING (org_id = c2c.current_org_id()
  AND c2c.has_org_permission(org_id, 'audit.read'));
ALTER POLICY credit_transactions_select ON c2c.credit_transactions USING (org_id = c2c.current_org_id()
  AND c2c.has_org_permission(org_id, 'billing.read'));
ALTER POLICY tasks_select ON c2c.tasks USING (org_id = c2c.current_org_id()
  AND created_by = c2c.current_user_id() AND c2c.has_org_permission(org_id, 'tasks.read'));
ALTER POLICY usage_records_select ON c2c.usage_records USING (org_id = c2c.current_org_id()
  AND (c2c.has_org_permission(org_id, 'billing.read')
       OR EXISTS (SELECT 1 FROM c2c.tasks t WHERE t.id = usage_records.task_id)));

ALTER POLICY sales_leads_select ON c2c.sales_leads USING (c2c.has_platform_permission('platform.sales.read'));
ALTER POLICY sales_activities_select ON c2c.sales_activities
  USING (c2c.has_platform_permission('platform.sales.read'));
"""


def _exec(sql: str) -> None:
    from sqlalchemy.util import await_only

    await_only(op.get_bind().connection.dbapi_connection.driver_connection.execute(sql))


def upgrade() -> None:
    _exec(UP)


def downgrade() -> None:
    _exec(DOWN)

"""Permission catalogue and the seed role bundles (spec Part 9).

Access is decided by permission keys, never by role names. Roles are just bundles, seeded into
the database by migration and editable later through the admin dashboard. This module is the
single source of truth for the *seed*; at runtime permissions are read from the database.
"""

from enum import StrEnum


class Scope(StrEnum):
    PLATFORM = "platform"
    ORGANIZATION = "organization"


# key -> (scope, description)
PERMISSIONS: dict[str, tuple[Scope, str]] = {
    # Organisation scope
    "org.read": (Scope.ORGANIZATION, "View organisation details"),
    "org.update": (Scope.ORGANIZATION, "Edit organisation details"),
    "org.delete": (Scope.ORGANIZATION, "Delete (deactivate) the organisation"),
    "members.read": (Scope.ORGANIZATION, "View members"),
    "members.invite": (Scope.ORGANIZATION, "Invite members and manage invitations"),
    "members.manage_roles": (Scope.ORGANIZATION, "Change member roles"),
    "members.remove": (Scope.ORGANIZATION, "Remove members"),
    "audit.read": (Scope.ORGANIZATION, "View the organisation audit log"),
    "billing.read": (Scope.ORGANIZATION, "View subscription and billing"),
    "billing.manage": (Scope.ORGANIZATION, "Change subscription and payment methods"),
    "finance.records.read": (Scope.ORGANIZATION, "View financial records"),
    "finance.records.write": (Scope.ORGANIZATION, "Edit financial records"),
    "payroll.read": (Scope.ORGANIZATION, "View confidential payroll information"),
    "tasks.create": (Scope.ORGANIZATION, "Create AI tasks"),
    "tasks.read": (Scope.ORGANIZATION, "View AI tasks and outputs"),
    "approvals.decide": (Scope.ORGANIZATION, "Approve or reject AI actions"),
    "knowledge.read": (Scope.ORGANIZATION, "Search and read the knowledge hub"),
    "knowledge.manage": (Scope.ORGANIZATION, "Upload and manage documents"),
    "agents.use": (Scope.ORGANIZATION, "Assign work to AI employees"),
    "integrations.manage": (Scope.ORGANIZATION, "Connect and disconnect integrations"),
    "settings.manage": (Scope.ORGANIZATION, "Manage organisation settings"),
    "business.read": (Scope.ORGANIZATION, "View clients, projects, service requests and deliverables"),
    "business.write": (Scope.ORGANIZATION, "Create and edit clients, projects, service requests and deliverables"),
    "business.delete": (Scope.ORGANIZATION, "Delete clients, projects, service requests and deliverables"),
    "support.manage": (Scope.ORGANIZATION, "Give C2C support time-limited read access and see its use"),
    # Platform scope
    "platform.orgs.read": (Scope.PLATFORM, "List organisations (metadata only, no customer content)"),
    "platform.users.manage": (Scope.PLATFORM, "Manage platform users"),
    "platform.agents.manage": (Scope.PLATFORM, "Manage AI employees, models and prompts"),
    "platform.config.manage": (Scope.PLATFORM, "Manage plans, credits and feature flags"),
    "platform.audit.read": (Scope.PLATFORM, "Read platform audit and security logs"),
    "platform.support_access": (Scope.PLATFORM, "Request time-limited, reasoned support access"),
    "platform.financials.read": (Scope.PLATFORM, "View C2C company financials (founder dashboard)"),
    "platform.enquiries.read": (Scope.PLATFORM, "Read website contact and consultation requests"),
    "platform.sales.read": (Scope.PLATFORM, "View the sales pipeline (leads and activities)"),
    "platform.sales.write": (Scope.PLATFORM, "Add and edit leads and log sales activities"),
    "platform.sales.delete": (Scope.PLATFORM, "Delete leads and sales activities"),
}

_ORG_ALL = [k for k, (s, _) in PERMISSIONS.items() if s is Scope.ORGANIZATION]
_PLATFORM_ALL = [k for k, (s, _) in PERMISSIONS.items() if s is Scope.PLATFORM]

# key -> (scope, display name, permissions)
ROLES: dict[str, tuple[Scope, str, list[str]]] = {
    "platform_owner": (Scope.PLATFORM, "Platform Owner", _PLATFORM_ALL),
    "platform_admin": (
        Scope.PLATFORM,
        "Platform Administrator",
        [p for p in _PLATFORM_ALL if p != "platform.financials.read"],
    ),
    "internal_employee": (
        Scope.PLATFORM,
        "Internal C2C Employee",
        [
            "platform.orgs.read",
            "platform.support_access",
            "platform.enquiries.read",
            "platform.sales.read",
            "platform.sales.write",
        ],
    ),
    "org_owner": (Scope.ORGANIZATION, "Organization Owner", _ORG_ALL),
    "org_admin": (
        Scope.ORGANIZATION,
        "Organization Administrator",
        [p for p in _ORG_ALL if p not in {"org.delete", "billing.manage", "payroll.read"}],
    ),
    "finance_manager": (
        Scope.ORGANIZATION,
        "Finance Manager",
        [
            "org.read",
            "members.read",
            "billing.read",
            "finance.records.read",
            "finance.records.write",
            "payroll.read",
            "tasks.create",
            "tasks.read",
            "approvals.decide",
            "knowledge.read",
            "agents.use",
            "business.read",
            "business.write",
        ],
    ),
    "department_manager": (
        Scope.ORGANIZATION,
        "Department Manager",
        [
            "org.read",
            "members.read",
            "tasks.create",
            "tasks.read",
            "approvals.decide",
            "knowledge.read",
            "knowledge.manage",
            "agents.use",
            "business.read",
            "business.write",
            "business.delete",
        ],
    ),
    "standard_employee": (
        Scope.ORGANIZATION,
        "Standard Employee",
        [
            "org.read",
            "members.read",
            "tasks.create",
            "tasks.read",
            "knowledge.read",
            "agents.use",
            "business.read",
            "business.write",
        ],
    ),
    "read_only_viewer": (
        Scope.ORGANIZATION,
        "Read-only Viewer",
        ["org.read", "members.read", "tasks.read", "knowledge.read", "business.read"],
    ),
}

OWNER_ROLE = "org_owner"

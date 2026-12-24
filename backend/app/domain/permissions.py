"""Permission codes, default roles and seeding of the access control tables."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Permission, Role, RolePermission

PERM_BILL_SALES = "sales.bill"
PERM_SELL_SCHEDULED = "sales.sell_scheduled"
PERM_DISCOUNT_ABOVE_LIMIT = "sales.discount_above_limit"
PERM_CANCEL_OR_REFUND = "sales.cancel_or_refund"
PERM_POST_PURCHASES = "purchases.post"
PERM_ADJUST_STOCK = "stock.adjust"
PERM_VIEW_COST_AND_PROFIT = "reports.view_cost_and_profit"
PERM_MANAGE_CATALOGUE = "catalogue.manage"
PERM_ADMINISTER = "admin.users_licence_restore"

OWNER_ROLE = "Owner"

PERMISSION_CATALOG: tuple[tuple[str, str, str], ...] = (
    (PERM_BILL_SALES, "Bill sales", "Create and save sales bills"),
    (PERM_SELL_SCHEDULED, "Sell scheduled drugs", "Bill Schedule H, H1 and X drugs"),
    (PERM_DISCOUNT_ABOVE_LIMIT, "Discount above limit", "Give discounts above the cashier limit"),
    (PERM_CANCEL_OR_REFUND, "Cancel invoice or refund", "Cancel an invoice or make a refund"),
    (PERM_POST_PURCHASES, "Post purchases", "Post purchase invoices and inward stock"),
    (PERM_ADJUST_STOCK, "Adjust stock", "Post stock adjustments and count differences"),
    (PERM_VIEW_COST_AND_PROFIT, "See cost and profit", "View cost, margin and profit reports"),
    (PERM_MANAGE_CATALOGUE, "Manage catalogue", "Create and edit products, salts and pack units"),
    (PERM_ADMINISTER, "Administer system", "Manage users, licence and restore"),
)

ALL_PERMISSIONS = frozenset(code for code, _name, _description in PERMISSION_CATALOG)

# Default roles from the blueprint. A Cashier can add a pharmacist's approval
# to a scheduled sale; that check runs only when credentials are supplied.
DEFAULT_ROLES: dict[str, tuple[str, frozenset[str]]] = {
    "Owner": ("Full access to the shop", ALL_PERMISSIONS),
    "Manager": (
        "Shop operations without user administration",
        frozenset(
            {
                PERM_BILL_SALES,
                PERM_SELL_SCHEDULED,
                PERM_DISCOUNT_ABOVE_LIMIT,
                PERM_CANCEL_OR_REFUND,
                PERM_POST_PURCHASES,
                PERM_ADJUST_STOCK,
                PERM_VIEW_COST_AND_PROFIT,
                PERM_MANAGE_CATALOGUE,
            }
        ),
    ),
    "Pharmacist": (
        "Billing and dispensing",
        frozenset(
            {PERM_BILL_SALES, PERM_SELL_SCHEDULED, PERM_CANCEL_OR_REFUND, PERM_MANAGE_CATALOGUE}
        ),
    ),
    "Cashier": (
        "Counter billing",
        frozenset({PERM_BILL_SALES, PERM_SELL_SCHEDULED}),
    ),
    "Inventory": (
        "Purchasing and stock inward",
        frozenset({PERM_POST_PURCHASES, PERM_MANAGE_CATALOGUE}),
    ),
}


def seed_default_roles(session: Session) -> None:
    """Insert missing permissions and default roles. Safe to call on every start."""
    new_codes: set[str] = set()
    for code, name, description in PERMISSION_CATALOG:
        if session.get(Permission, code) is None:
            session.add(Permission(code=code, name=name, description=description))
            new_codes.add(code)
    for role_name, (description, codes) in DEFAULT_ROLES.items():
        existing = session.scalar(select(Role).where(Role.name == role_name))
        if existing is None:
            role = Role(name=role_name, description=description, is_system=True)
            session.add(role)
            session.flush()
            for code in sorted(codes):
                session.add(RolePermission(role_id=role.id, permission_code=code))
        else:
            for code in sorted(codes & new_codes):
                if session.get(RolePermission, (existing.id, code)) is None:
                    session.add(RolePermission(role_id=existing.id, permission_code=code))
    session.commit()

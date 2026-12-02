"""Work item 027-2.3 額改定要件審査 — recorded mock builder output (synthetic data only)."""
from . import core


# 機能ID: 0270238
def recalc(household, as_of):
    """Age/order 額改定 for the month: the recalculated monthly amount (oracle monthly_amount shape)."""
    return core.amount(household, as_of)

"""Work item 027-6.2 支払額算定 — recorded mock builder output (synthetic data only)."""
from . import core


# 機能ID: 0270304
def payment_amount(household, as_of):
    """Automatic monthly 支払額 calculation (oracle monthly_amount shape)."""
    return core.amount(household, as_of)

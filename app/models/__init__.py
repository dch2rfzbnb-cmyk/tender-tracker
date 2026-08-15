"""ORM-модели.

Импортируются все разом: SQLAlchemy разрешает строковые ссылки в
relationship только среди уже зарегистрированных классов.
"""

from app.models.company import Company, Contractor
from app.models.lot import Bid, BidStatus, Lot
from app.models.tender import Tender, TenderStatusHistory

__all__ = [
    "Bid",
    "BidStatus",
    "Company",
    "Contractor",
    "Lot",
    "Tender",
    "TenderStatusHistory",
]

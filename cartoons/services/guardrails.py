"""Monthly budget + hourly rate limit, both computed from the Generation table."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.utils import timezone

from ..models import Generation


def month_start():
    now = timezone.localtime()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month_total() -> Decimal:
    total = Generation.objects.filter(created_at__gte=month_start()).aggregate(s=Sum("estimated_cost"))["s"]
    return total or Decimal("0")


def last_hour_count() -> int:
    return Generation.objects.filter(created_at__gte=timezone.now() - timedelta(hours=1)).count()


def price_for(model: str) -> Decimal:
    return Decimal(str(settings.GEMINI_MODELS.get(model, {}).get("price_per_image", 0.134)))


@dataclass
class CostStatus:
    spent: Decimal
    budget: Decimal

    @property
    def ratio(self):
        return float(self.spent / self.budget) if self.budget else 1.0

    @property
    def level(self):
        if self.ratio >= 1:
            return "over"
        if self.ratio >= settings.BUDGET_WARNING_RATIO:
            return "warn"
        return "ok"


def cost_status() -> CostStatus:
    return CostStatus(spent=month_total(), budget=Decimal(str(settings.MONTHLY_BUDGET_USD)))


def check_allowed(*, model: str, n_images: int) -> str | None:
    """Return a plain-English reason if this request must be blocked, else None."""
    status = cost_status()
    projected = price_for(model) * n_images
    if status.spent + projected > status.budget:
        return (
            f"Monthly budget reached: you've spent about ${status.spent:.2f} of your "
            f"${status.budget:.2f} limit this month, and this request would add ~${projected:.2f}. "
            "Raise MONTHLY_BUDGET_USD in .env and restart if you want to keep going."
        )
    used = last_hour_count()
    limit = settings.MAX_GENERATIONS_PER_HOUR
    if used + n_images > limit:
        left = max(limit - used, 0)
        return (
            f"Rate limit: {used} of {limit} images generated in the last hour "
            f"({left} left, this request needs {n_images}). Wait a bit, or untick '4 variants'."
        )
    return None

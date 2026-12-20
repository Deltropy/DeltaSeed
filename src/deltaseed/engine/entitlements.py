"""Generic metered usage quotas and plan entitlements for SaaS modules.

Unlike LLM token usage (which is informational), entitlements enforce hard per-plan
limits on any business metric (``api_calls``, ``documents``, ``exports``, ``seats``)
and raise ``QuotaExceededError`` when a workspace exhausts its allowance.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any, Literal

from deltaseed.storage.collections import CollectionStore

QuotaPeriod = Literal["day", "month", "all"]


class QuotaExceededError(RuntimeError):
    """Raised when a workspace exceeds its plan allowance for a metered metric."""

    def __init__(
        self,
        *,
        metric: str,
        used: int,
        limit: int,
        plan: str,
        period: str,
    ) -> None:
        self.metric = metric
        self.used = used
        self.limit = limit
        self.plan = plan
        self.period = period
        super().__init__(
            f"Workspace plan '{plan}' exceeded quota for '{metric}' ({used}/{limit} per {period})."
        )

    def to_detail(self) -> dict[str, Any]:
        return {
            "code": "quota_exceeded",
            "message": str(self),
            "metric": self.metric,
            "used": self.used,
            "limit": self.limit,
            "plan": self.plan,
            "period": self.period,
        }


def period_bucket(period: QuotaPeriod, now: datetime | None = None) -> str:
    ts = now or datetime.now(UTC)
    if period == "day":
        return ts.strftime("%Y-%m-%d")
    if period == "month":
        return ts.strftime("%Y-%m")
    if period == "all":
        return "all"
    raise ValueError(f"Unsupported quota period: {period!r}")


class EntitlementService:
    """Tenant-scoped metered counters and plan limit enforcement."""

    COLLECTION = "metered_quotas"

    def __init__(self, collections: CollectionStore) -> None:
        self._col = collections.collection(self.COLLECTION)
        self._locks: dict[str, asyncio.Lock] = {}

    def _lock_for(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    @staticmethod
    def _doc_id(metric: str, period: QuotaPeriod) -> str:
        clean = (metric or "").strip()
        if not clean:
            raise ValueError("metric must be a non-empty string.")
        return f"{clean}:{period_bucket(period)}"

    async def usage(
        self, tenant_id: str, metric: str, *, period: QuotaPeriod = "month"
    ) -> int:
        doc = await self._col.get(self._doc_id(metric, period), tenant_id=tenant_id)
        if doc is None:
            return 0
        return int(doc["data"].get("used", 0))

    async def record(
        self,
        tenant_id: str,
        metric: str,
        *,
        quantity: int = 1,
        period: QuotaPeriod = "month",
    ) -> int:
        if quantity < 0:
            raise ValueError("quantity must be non-negative.")
        doc_id = self._doc_id(metric, period)
        async with self._lock_for(f"{tenant_id}:{doc_id}"):
            doc = await self._col.get(doc_id, tenant_id=tenant_id)
            used = int(doc["data"].get("used", 0)) if doc else 0
            updated = used + quantity
            await self._col.put(
                doc_id,
                {"metric": metric, "period": period, "used": updated},
                tenant_id=tenant_id,
            )
            return updated

    async def check(
        self,
        tenant_id: str,
        *,
        plan: str,
        metric: str,
        limits: dict[str, int | None],
        quantity: int = 1,
        period: QuotaPeriod = "month",
    ) -> dict[str, Any]:
        used = await self.usage(tenant_id, metric, period=period)
        limit = limits.get(plan)
        allowed = True if limit is None else (used + quantity <= limit)
        remaining = None if limit is None else max(0, limit - used)
        return {
            "allowed": allowed,
            "used": used,
            "limit": limit,
            "remaining": remaining,
            "plan": plan,
            "metric": metric,
            "period": period,
        }

    async def consume(
        self,
        tenant_id: str,
        *,
        plan: str,
        metric: str,
        limits: dict[str, int | None],
        quantity: int = 1,
        period: QuotaPeriod = "month",
    ) -> dict[str, Any]:
        """Atomically check plan allowance and increment usage, or raise ``QuotaExceededError``."""
        if quantity < 0:
            raise ValueError("quantity must be non-negative.")
        doc_id = self._doc_id(metric, period)
        limit = limits.get(plan)
        async with self._lock_for(f"{tenant_id}:{doc_id}"):
            doc = await self._col.get(doc_id, tenant_id=tenant_id)
            used = int(doc["data"].get("used", 0)) if doc else 0
            if limit is not None and used + quantity > limit:
                raise QuotaExceededError(
                    metric=metric, used=used, limit=limit, plan=plan, period=period
                )
            updated = used + quantity
            await self._col.put(
                doc_id,
                {"metric": metric, "period": period, "used": updated},
                tenant_id=tenant_id,
            )
        remaining = None if limit is None else max(0, limit - updated)
        return {
            "used": updated,
            "limit": limit,
            "remaining": remaining,
            "plan": plan,
            "metric": metric,
            "period": period,
        }

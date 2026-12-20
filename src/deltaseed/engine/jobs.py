"""Tenant-scoped async background job runner for long-running SaaS operations.

Modules submit coroutines (AI document pipelines, bulk exports, webhook deliveries)
and return HTTP 202 with a ``job_id``. Job state is persisted in the tenant-scoped
collection store and progress events are published to ``svc.event_bus``.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

from deltaseed.storage.collections import CollectionStore

logger = logging.getLogger(__name__)

MAX_ERROR_LENGTH = 500


class JobContext:
    """Progress reporter passed into a running job coroutine."""

    def __init__(self, runner: JobRunner, *, tenant_id: str, job_id: str) -> None:
        self._runner = runner
        self.tenant_id = tenant_id
        self.job_id = job_id

    async def update(self, *, progress: int | None = None, message: str | None = None) -> None:
        updates: dict[str, Any] = {}
        if progress is not None:
            updates["progress"] = max(0, min(100, int(progress)))
        if message is not None:
            updates["message"] = str(message)[:240]
        if updates:
            await self._runner._update_job(self.tenant_id, self.job_id, updates)


JobFn = Callable[[JobContext], Awaitable[Any]]


class JobRunner:
    """In-process async job runner with persisted tenant-scoped state."""

    COLLECTION = "background_jobs"

    def __init__(self, collections: CollectionStore, event_bus: Any | None = None) -> None:
        self._col = collections.collection(self.COLLECTION)
        self._event_bus = event_bus
        self._tasks: dict[str, asyncio.Task[Any]] = {}

    async def submit(
        self,
        *,
        tenant_id: str,
        kind: str,
        runner: JobFn,
        owner_user_id: str = "",
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean_kind = (kind or "").strip()
        if not clean_kind:
            raise ValueError("Job kind must be a non-empty string.")
        job_id = uuid.uuid4().hex
        now = datetime.now(UTC).isoformat()
        initial = {
            "kind": clean_kind,
            "status": "queued",
            "progress": 0,
            "message": "",
            "payload": dict(payload or {}),
            "result": None,
            "error": "",
            "started_at": "",
            "finished_at": "",
            "queued_at": now,
        }
        doc = await self._col.put(
            job_id, initial, tenant_id=tenant_id, owner_user_id=owner_user_id
        )
        task = asyncio.create_task(self._execute(tenant_id, job_id, runner))
        self._tasks[job_id] = task
        task.add_done_callback(lambda _t, jid=job_id: self._tasks.pop(jid, None))
        return self._format(doc)

    async def _execute(self, tenant_id: str, job_id: str, runner: JobFn) -> None:
        await self._update_job(
            tenant_id,
            job_id,
            {"status": "running", "started_at": datetime.now(UTC).isoformat()},
        )
        ctx = JobContext(self, tenant_id=tenant_id, job_id=job_id)
        try:
            result = await runner(ctx)
        except asyncio.CancelledError:
            await self._update_job(
                tenant_id,
                job_id,
                {"status": "cancelled", "finished_at": datetime.now(UTC).isoformat()},
            )
            raise
        except Exception as exc:
            logger.exception("Background job %s failed", job_id)
            await self._update_job(
                tenant_id,
                job_id,
                {
                    "status": "failed",
                    "error": str(exc)[:MAX_ERROR_LENGTH] or exc.__class__.__name__,
                    "finished_at": datetime.now(UTC).isoformat(),
                },
            )
            return
        await self._update_job(
            tenant_id,
            job_id,
            {
                "status": "succeeded",
                "progress": 100,
                "result": result,
                "finished_at": datetime.now(UTC).isoformat(),
            },
        )

    async def _update_job(
        self, tenant_id: str, job_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        doc = await self._col.patch(job_id, updates, tenant_id=tenant_id)
        if doc is not None and self._event_bus is not None:
            publish = getattr(self._event_bus, "publish", None)
            if callable(publish):
                try:
                    await publish(f"jobs:{tenant_id}:{job_id}", self._format(doc))
                except Exception:
                    logger.debug("Failed to publish job update for %s", job_id, exc_info=True)
        return doc

    async def get(self, job_id: str, *, tenant_id: str) -> dict[str, Any] | None:
        doc = await self._col.get(job_id, tenant_id=tenant_id)
        return self._format(doc) if doc is not None else None

    async def list(
        self, *, tenant_id: str, limit: int = 50, offset: int = 0
    ) -> dict[str, Any]:
        bounded_limit = max(1, min(int(limit), 200))
        bounded_offset = max(0, int(offset))
        docs = await self._col.list(
            tenant_id=tenant_id, limit=bounded_limit, offset=bounded_offset
        )
        total = await self._col.count(tenant_id=tenant_id)
        return {
            "items": [self._format(doc) for doc in docs],
            "total": total,
            "limit": bounded_limit,
            "offset": bounded_offset,
        }

    async def cancel(self, job_id: str, *, tenant_id: str) -> dict[str, Any] | None:
        doc = await self._col.get(job_id, tenant_id=tenant_id)
        if doc is None:
            return None
        status = doc["data"].get("status")
        if status in {"succeeded", "failed", "cancelled"}:
            return self._format(doc)
        task = self._tasks.get(job_id)
        if task is not None and not task.done():
            task.cancel()
        updated = await self._update_job(
            tenant_id,
            job_id,
            {"status": "cancelled", "finished_at": datetime.now(UTC).isoformat()},
        )
        return self._format(updated) if updated is not None else self._format(doc)

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()

    @staticmethod
    def _format(doc: dict[str, Any]) -> dict[str, Any]:
        data = doc["data"]
        return {
            "job_id": doc["doc_id"],
            "tenant_id": doc["tenant_id"],
            "owner_user_id": doc["owner_user_id"],
            "kind": data.get("kind", ""),
            "status": data.get("status", "queued"),
            "progress": int(data.get("progress", 0)),
            "message": data.get("message", ""),
            "result": data.get("result"),
            "error": data.get("error", ""),
            "created_at": doc["created_at"],
            "updated_at": doc["updated_at"],
            "started_at": data.get("started_at", ""),
            "finished_at": data.get("finished_at", ""),
        }

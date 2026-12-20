"""Idempotent SQL schema migration hook for relational product modules.

Modules that outgrow the schemaless ``svc.collections`` store can attach
``SchemaMigration`` entries to their ``Feature`` declaration. DeltaSeed applies each
migration once per database (tracked in ``schema_migrations``) across both SQLite and
PostgreSQL, and enables PostgreSQL RLS policies for any declared ``rls_tables``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_MIGRATION_ID_RE = re.compile(r"^[a-z][a-z0-9_-]{1,63}$")
_TABLE_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")


@dataclass(frozen=True)
class SchemaMigration:
    id: str
    sqlite_sql: str
    postgres_sql: str
    rls_tables: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _MIGRATION_ID_RE.fullmatch(self.id):
            raise ValueError(
                f"Invalid migration id '{self.id}': must match {_MIGRATION_ID_RE.pattern}"
            )
        for table in self.rls_tables:
            if not _TABLE_RE.fullmatch(table):
                raise ValueError(f"Invalid SQL table identifier in rls_tables: '{table}'")

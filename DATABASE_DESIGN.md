# CampusConnect — Database Design

ORM integration: **Flask-SQLAlchemy** (the `db = SQLAlchemy()` extension object).
Migration tool: **Flask-Migrate** (wraps Alembic and is wired to Flask-SQLAlchemy).
Target databases: SQLite (dev), Postgres (prod, Phase 8). Schema is written to
be portable: no SQLite-only syntax survives into the `models/` package.

## Entity overview

    users ────< bookmarks >──── opportunities
      │                             │
      ├──< audit_log.actor          ├── submitted_by → users
                                    └── reviewed_by  → users

Four tables. `categories` is not a table; it is a string column with a fixed
allowed set, validated in Python.

## Table: users

| column           | type     | null | default | notes                                      |
|------------------|----------|------|---------|--------------------------------------------|
| id               | int PK   | no   | auto    |                                            |
| email            | varchar  | no   |         | unique, stored lowercase, indexed          |
| password_hash    | varchar  | no   |         | werkzeug output                            |
| full_name        | varchar  | no   |         |                                            |
| university       | varchar  | yes  | NULL    | optional per founder directive             |
| level            | varchar  | yes  | NULL    | 100/200/300/400/500/alumni, validated      |
| is_admin         | boolean  | no   | false   |                                            |
| is_active        | boolean  | no   | true    | soft deactivate                            |
| email_verified   | boolean  | no   | false   | Phase 2                                    |
| created_at       | datetime | no   | now()   | UTC                                        |
| last_login_at    | datetime | yes  | NULL    | UTC                                        |

Indexes: `email` (unique).

## Table: opportunities

| column             | type     | null | default   | notes                                       |
|--------------------|----------|------|-----------|---------------------------------------------|
| id                 | int PK   | no   | auto      |                                             |
| slug               | varchar  | no   |           | unique, url-safe, from title                |
| title              | varchar  | no   |           |                                             |
| category           | varchar  | no   |           | one of six, validated in Python             |
| summary            | text     | no   |           | 160–280 chars target                        |
| description        | text     | no   |           |                                             |
| organization       | varchar  | no   |           |                                             |
| source_url         | text     | no   |           | must start with http:// or https://         |
| source_checked_at  | datetime | yes  | NULL      | set by reviewing admin; required on approve |
| deadline           | date     | yes  | NULL      | NULL = rolling                              |
| start_date         | date     | yes  | NULL      |                                             |
| location           | varchar  | yes  | NULL      |                                             |
| is_remote          | boolean  | no   | false     |                                             |
| eligibility        | text     | yes  | NULL      |                                             |
| how_to_apply       | text     | yes  | NULL      |                                             |
| status             | varchar  | no   | 'pending' | pending/approved/rejected/expired/archived  |
| rejection_reason   | text     | yes  | NULL      | required when status = rejected             |
| submitted_by       | int FK   | no   |           | users.id                                    |
| reviewed_by        | int FK   | yes  | NULL      | users.id; required on approve               |
| reviewed_at        | datetime | yes  | NULL      | required on approve                         |
| created_at         | datetime | no   | now()     |                                             |
| updated_at         | datetime | no   | now()     |                                             |

Indexes:
- `slug` (unique)
- `status`
- `category`
- `deadline`
- composite `(status, deadline)`, index name `ix_opportunities_status_deadline`,
  for the closing-soon query

Constraints (application + DB where portable):
- `status` in allowed set.
- `category` in allowed set.
- If `status = 'approved'`: `source_url`, `source_checked_at`, `reviewed_by`,
  `reviewed_at` must be non-null.
- If `status = 'rejected'`: `rejection_reason` non-null.
- `source_url` matches `^https?://`.

**Note on self-approval.** At MVP there is one admin, and `reviewed_by` will
equal `submitted_by` for every self-authored opportunity. This is not a bypass;
it is the workflow (see PROJECT_REQUIREMENTS F10). The audit log distinguishes
self-approval via `metadata = {"self_approval": true}`. No schema change is
needed — the fields behave identically whether the reviewer matches the
submitter or not.

## Table: bookmarks

| column          | type     | null | default |
|-----------------|----------|------|---------|
| id              | int PK   | no   | auto    |
| user_id         | int FK   | no   |         |
| opportunity_id  | int FK   | no   |         |
| created_at      | datetime | no   | now()   |

Unique: `(user_id, opportunity_id)`.
Foreign keys: `user_id → users.id ON DELETE CASCADE`,
`opportunity_id → opportunities.id ON DELETE CASCADE`.

## Table: audit_log

| column        | type     | null | default |
|---------------|----------|------|---------|
| id            | int PK   | no   | auto    |
| actor_id      | int FK   | no   |         |
| action        | varchar  | no   |         |
| target_type   | varchar  | no   |         |
| target_id     | int      | no   |         |
| metadata      | text     | yes  | NULL    |
| created_at    | datetime | no   | now()   |

Allowed actions: `opportunity_created`, `opportunity_approved`,
`opportunity_rejected`, `opportunity_expired`, `opportunity_edited`,
`user_created`, `user_deactivated`, `user_password_changed`.
`metadata` is JSON-encoded. Index: `(created_at DESC)`.

## Timestamp storage (UTC)

All timestamp columns across all four tables follow the same rule:

- Column type: `DateTime(timezone=False)`.
- Values are stored in UTC.
- Convert UTC timestamps to the user's local timezone only at display time.
- Python defaults must generate consistent UTC values compatible with this
  storage approach. The standard pattern is a helper:

      from datetime import datetime, timezone

      def utcnow():
          return datetime.now(timezone.utc).replace(tzinfo=None)

  This produces a naive datetime whose value is UTC — matching what
  `DateTime(timezone=False)` stores, without timezone-aware/naive mixing at
  the driver boundary.

This applies to `users.created_at`, `users.last_login_at`,
`opportunities.source_checked_at`, `opportunities.reviewed_at`,
`opportunities.created_at`, `opportunities.updated_at`,
`bookmarks.created_at`, and `audit_log.created_at`.

## Foreign-key enforcement in SQLite

**SQLite has foreign-key enforcement OFF by default on every connection.**
Unlike Postgres (ON by default), SQLite accepts `FOREIGN KEY` clauses in DDL
but does not enforce them until a per-connection pragma is executed. Without
intervention, a bookmark can reference `user_id = 99999` and the DB will not
complain until you try a JOIN. That is not acceptable.

Each new SQLite connection must run `PRAGMA foreign_keys = ON`. With
Flask-SQLAlchemy, the standard way is an event listener registered on the
SQLAlchemy engine:


```python
# db.py
import sqlite3
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import event
from sqlalchemy.engine import Engine

db = SQLAlchemy()

@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, connection_record):
    if isinstance(dbapi_connection, sqlite3.Connection):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.close()
```

- The `isinstance` check means Postgres connections (in production) are
  unaffected. The pragma is SQLite-specific.
- The listener is registered once, at import time of `db.py`. Every connection
  SQLAlchemy opens after that will have FKs enforced.
- This is the documented SQLAlchemy pattern. Do not use `connect_args` tricks
  or per-query `PRAGMA` — they are fragile and do not cover the whole pool.

**Test to prove it works** (Phase 2, `tests/test_db_constraints.py`):

```python
import pytest
from sqlalchemy.exc import IntegrityError


def test_bookmark_requires_existing_user(db_session, sample_opportunity):
    # sample_opportunity is a valid persisted Opportunity fixture.
    # user_id 99999 does not exist, so the user FK must reject this row.
    bookmark = Bookmark(
        user_id=99999,
        opportunity_id=sample_opportunity.id,
    )
    db_session.add(bookmark)
    with pytest.raises(IntegrityError):
        db_session.commit()
```

The test uses a valid `Opportunity` fixture so the only invalid reference is
`user_id`. If this test does not raise `IntegrityError`, the `bookmarks.user_id`
foreign key is not being enforced by SQLite.

## Search — SQLite FTS5 with LIKE fallback

A virtual table mirrors title, summary, and description:

    CREATE VIRTUAL TABLE opportunities_fts USING fts5(
        title, summary, description,
        content='opportunities',
        content_rowid='id'
    );

Triggers keep it in sync (INSERT / UPDATE / DELETE triggers mirrored in
`migrations/` at the point FTS is added).

**FTS5 must be tested in Termux before Phase 5.** Run once, Phase 1, Task 1.9:

    python -c "import sqlite3; c=sqlite3.connect(':memory:'); c.execute('CREATE VIRTUAL TABLE t USING fts5(x)'); print('FTS5 OK')"

If it prints `FTS5 OK`, use the virtual table. If it raises, fall back to:

    WHERE title LIKE :q OR summary LIKE :q

The service layer exposes `search(query) -> list[Opportunity]`, hiding which
implementation is active. Only the service module knows.

**Postgres migration note.** Postgres has `tsvector` / `to_tsquery`, not FTS5.
The `search()` service function is the abstraction boundary; the route layer
never sees the SQL. Document the Postgres search plan in DECISIONS.md when
Phase 8 opens.

## Migrations

- Managed by Flask-Migrate (Alembic under Flask-SQLAlchemy wiring).
- First migration in Phase 2, once all four models (User, Opportunity,
  Bookmark, and AuditLog) are defined and imported into SQLAlchemy metadata.
- Every schema change is a new migration. `flask db downgrade -1` must work
  for every migration until MVP.
- `flask db migrate` output is always reviewed before `flask db upgrade`.

## Seed data

- `scripts/seed_dev.py` creates:
  - One admin user and one student user (passwords from env in dev).
  - Six approved opportunities, one per category, pointing at real, live,
    publicly verifiable source URLs. Never fabricated.
  - One pending opportunity.
  - One rejected opportunity.
- Idempotent: re-running updates users, does not duplicate opportunities.
- If a real live source cannot be found for a category at seed time, leave
  that category out. **No fabricated data.**

## Backups

- Dev: `scripts/backup_dev.sh` copies `instance/app.db` to
  `instance/backups/app-YYYYMMDD-HHMMSS.db`.
- Prod: managed by the provider (Neon free tier recommended; final decision
  Phase 8). Document the provider's backup policy in DECISIONS.md.

## Postgres portability checklist

- `Boolean` for flags, not `TINYINT`.
- `DateTime(timezone=False)` for timestamps; store UTC; convert on display.
- `Text` for long text; `String(120)` for names, URLs, organizations.
- No SQLite-only features in the `models/` package. No `AUTOINCREMENT`, no
  `INTEGER PRIMARY KEY`, no `PRAGMA` in code. SQLAlchemy generates
  dialect-appropriate DDL.
- The FTS5 virtual table is the one exception; isolate it in the search service.
- The FK pragma listener is SQLite-only; guard with `isinstance`.

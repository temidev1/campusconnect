# CampusConnect — Project State

## Current Phase
Phase 2 — Data Layer

## Completed

### Phase 0 — Analysis and Approval
- Architecture approved.
- Project requirements approved.
- Database design approved and saved in `DATABASE_DESIGN.md`.
- Five open decisions resolved.

### Phase 1 — Foundation
- Flask application factory and basic routes.
- Jinja2 templates and basic CSS.
- Environment-based configuration.
- GitHub repository and Render deployment configuration.
- Live at https://campusconnect-l57d.onrender.com/

### Phase 2 — Data Layer
- Flask-SQLAlchemy initialized.
- SQLite foreign-key enforcement listener configured (`foreign_keys = 1` verified at the connection level).
- User model created with password hashing.
- Opportunity model created to match the approved `DATABASE_DESIGN.md`:
  - `source_checked_at` nullable.
  - Composite index `ix_opportunities_status_deadline`.
  - Naive UTC timestamps via `utcnow()` helper.

## In Progress
- Preparing Bookmark and AuditLog models.
- Tracking `DATABASE_DESIGN.md`, `PROJECT_STATE.md`, and `TASK_TRACKER.md` in Git.

## Outstanding Issues
- `models/bookmark.py` and `models/audit.py` pending.
- Flask-Migrate initialization and first migration pending.
- FK enforcement test pending.
- Pytest scaffold and services layer pending.

## Next Task
Phase 2, Task 2.4 — Create the Bookmark and AuditLog models in accordance with `DATABASE_DESIGN.md`.

## Important Project Decisions
- Development database: SQLite.
- Production database: PostgreSQL (planned for Phase 8).
- Models organized in the `models/` package.
- All timestamps use naive UTC values with `DateTime(timezone=False)`.
- One task at a time, with inspection and testing before moving forward.

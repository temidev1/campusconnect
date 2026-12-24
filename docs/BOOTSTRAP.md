# Admin bootstrap on Render (production)

## Why this exists

Render Free has no SSH and no one-off jobs, and the free filesystem is
ephemeral. Every deploy starts from an empty `instance/app.db`. To log into
`/admin/` on the live site, an admin account must be created during deploy.

`flask create-admin` is the local tool for this. On Render it cannot be run
interactively, so `bootstrap-admin` runs as part of the Start Command.

## Execution order (do not reorder)

    flask --app wsgi db upgrade && flask --app wsgi bootstrap-admin && gunicorn wsgi:app

1. `db upgrade` runs first. The schema is created before any code queries `users`.
2. `bootstrap-admin` runs second. It checks `APP_ENV=production`, `TESTING=False`,
   the env vars, and existing rows. It is idempotent.
3. `gunicorn` starts only if both previous steps succeeded (`&&`).

## Why not inside `create_app()`

Flask loads the app object before the CLI command executes. Any DB query inside
`create_app()` would run before `db upgrade`, against a fresh empty database
with no tables. Bootstrap must come after migrations, which the CLI command
order guarantees.

## Environment variables (set in Render dashboard before deploying the new Start Command)

- `ADMIN_BOOTSTRAP_EMAIL` — admin email, max 120 chars, valid format.
- `ADMIN_BOOTSTRAP_PASSWORD` — 15 to 128 characters.
- `ADMIN_BOOTSTRAP_NAME` — optional display name, max 120 chars. Defaults to `Administrator`.

Set these **before** saving the new Start Command in the Render dashboard.
Otherwise the first deploy with the new command will fail at the
`bootstrap-admin` step and gunicorn will not start.

## Procfile vs Render dashboard Start Command

- `Procfile` line includes the `web: ` prefix:

      web: flask --app wsgi db upgrade && flask --app wsgi bootstrap-admin && gunicorn wsgi:app

- Render dashboard Start Command field takes the body only, without `web:`:

      flask --app wsgi db upgrade && flask --app wsgi bootstrap-admin && gunicorn wsgi:app

If the dashboard value and Procfile diverge, the dashboard wins on Render.
Keep them aligned, minus the prefix.

## Removal procedure after the Phase 8 Postgres migration

The bootstrap becomes unnecessary once the database is persistent (Postgres).
After Phase 8 moves production to Postgres and an admin has been created once
with `flask create-admin` against the persistent DB:

1. Verify an admin exists in Postgres:

       SELECT email FROM users WHERE is_admin = true;

2. Delete env vars from the Render dashboard:
   - `ADMIN_BOOTSTRAP_EMAIL`
   - `ADMIN_BOOTSTRAP_PASSWORD`
   - `ADMIN_BOOTSTRAP_NAME`

3. Revert the Start Command on Render and in `Procfile` to:

       web: flask --app wsgi db upgrade && gunicorn wsgi:app

4. Delete the `bootstrap-admin` command from `app/cli.py` and its registration
   line in `app/__init__.py`.
5. Delete `tests/test_bootstrap.py` and the `Procfile` order test.
6. Commit `chore: remove admin bootstrap after Postgres migration` and push.
7. Confirm Render boots and `/admin/` returns 200 as the persistent admin.

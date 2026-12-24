## Production admin bootstrap via CLI, after migrations

Decision: `bootstrap-admin` runs as a Flask CLI command placed after
`db upgrade` in the Render Start Command. It is not called from
`create_app()`.

Rationale: Flask loads the application object before executing a CLI command in
the same chain. Startup-time DB access would query the `users` table before
`db upgrade` created it. A CLI command placed after `db upgrade` guarantees
schema exists. Idempotent and refuses outside `APP_ENV=production` and when
`TESTING` is true.

Removal: documented in `docs/BOOTSTRAP.md`, planned after Phase 8 moves
production to Postgres.

## WTForms SelectChoice (no tuple choices, no pin)

Decision: use `wtforms.fields.choices.SelectChoice` for all `SelectField`
choices, in existing and new forms. Do not pin WTForms to preserve deprecated
tuple choices.

Rationale: WTForms 3.3.2 installed. `SelectChoice(value, label)` confirmed by
inspection. Tuple choices emit a `DeprecationWarning` and would break in
WTForms 3.4. Converting to `SelectChoice` now avoids a future break and removes
the warning from the test output.

Follow-up: existing `LEVEL_CHOICES` in `app/forms.py` converted to `SelectChoice`
as Task 4.5a; new admin forms use `SelectChoice` from the start. A test asserts
no `SelectField` `DeprecationWarning` is emitted when the forms are constructed
and rendered.

# MyBudget

A macOS SwiftUI app (`app/`) backed by a Rust HTTP server (`server/`), so a web client can reuse the server later. `testsuite/` is a separate Rust crate that starts the server as a subprocess and tests it over HTTP. All three are git submodules.

## Branches

Work on `main`, in the superproject and in each submodule (`app/`, `server/`, `testsuite/`). Don't create feature branches; commit to `main`. Don't push without asking.

## Adversarial development

Server work goes through two agents, each run by `scripts/lane.sh` in its own sandbox:

- **tester**: writes tests in `testsuite/` from `spec/SPEC.md`. Can't write anywhere else.
- **implementer**: writes `server/`. Can't write anywhere else, and can't read `testsuite/` at all. It only learns which tests fail, by name and clause, and can dispute any of them.

`spec/SPEC.md` is the contract; its Scope section says what tests don't hold the server to. `spec/` is edited by humans or by the session running the rounds, never by the tester or implementer. Only the tester adds or changes tests in `testsuite/`. The session running the rounds may delete tests, and nothing else there, when a ruling upholds a dispute (`spec/ROADMAP.md`, step 5). `roles/` and `app/` are edited by humans or their own sessions, never by the tester or implementer. `scripts/judge.sh` builds and tests the committed code in a macOS sandbox, and its result is the one that counts.

Each test in `testsuite/tests/` is named after the clause it checks: `spec_3_2_...` checks SPEC 3.2.

## Commands

- `scripts/test.sh`: build the server and run the test suite (not available to the implementer).
- `scripts/judge.sh`: the authoritative run.
- `cargo xtask round "<task>"`: tester and implementer at the same time → implementer until green (2 more runs by default) → one tester attack. `--start tester` runs the tester first instead. Takes `--start`, `--max-fixes`, `--max-attacks`, `--round` and `--events`, or the matching environment variables. Workflow scripts are being ported to `xtask/` one at a time; the root Cargo workspace holds only `xtask`, so `server/` and `testsuite/` keep their own lockfiles.
- `scripts/round.sh "<task>"`: the bash original, kept as the fallback, with the same exit statuses and events. It always runs the tester first, as `--start tester` does.

## Plan file schema

Each plan is one SQLite file (SPEC section 15), and the human queries and edits these files by hand. Any change to their layout, whether a schema brief under `spec/` or a migration in `server/migrations/`, follows these rules. Migration 6 (`06-integer-ids`) is the reference.

- **Readable by a person with `sqlite3`.**
  - Name tables in the singular (`account`, `category`). `transactions` is the one exception, since `transaction` is an SQL keyword.
  - Name columns after what they hold: a link is `<table>_id`, a flag says what's true when it's `1` (`closed`, `approved`).
  - Ids are small integers, numbered per table.
  - Store values as a reader would expect them:
    - dates as `YYYY-MM-DD` text and months as `YYYY-MM`
    - closed sets as their API names (`'uncleared'`, `'set_aside'`), not codes
    - flags as `0`/`1`
    - amounts as integer milliunits
  - Fixed rows the code depends on, such as Ready to Assign, get small constant ids that a migration creates.
  - Comment each table in `up.sql`.
- **SQLite enforces integrity, not just the server.**
  - Every link is a `FOREIGN KEY`. Links are deferred to commit, with no cascades (see `spec/ROADMAP.md`, "Decisions the draft makes").
  - Every closed set, range, length and format the spec gives gets a `CHECK`. Examples: `cleared IN (...)`, `date IS date(date)`, `length(name) BETWEEN 1 AND 100`.
  - A column is `NOT NULL` unless `NULL` means something.
  - Natural keys get `UNIQUE`, partial if need be.
  - Ids are `INTEGER PRIMARY KEY AUTOINCREMENT`, so a deleted id isn't handed out again.
  - Rules SQL can't state, such as a split's parts adding up, are checked when the file loads. A file that breaks any rule is skipped (15.7).
- **Normalized, with each fact stored once.**
  - Store no column that can be worked out from others: no balances, counts, cached totals, or copies of another row's name or id. Version 5 dropped `account_import_ids` for this.
  - Every table has its own key, and refers to other rows only through foreign keys.
  - A `position` column exists only where clients choose the order (groups and categories). Elsewhere, id order is creation order.
  - If something must break one of these rules, say why in a comment in `up.sql`.
- **Every layout change is a new schema version** with an up and a down (15.8, 15.9). Afterwards, regenerate `docs/plan-file-erd.*` from a new plan file. `docs/plan-file-erd.py <file> docs/plan-file-erd.dot` writes the `.dot`. Then run `dot -Tsvg` on it, and render the PNG from the SVG with `rsvg-convert -z 1.171875`.

## Resuming the work

`spec/ROADMAP.md` has where the YNAB-style spec stands, how to run and settle rounds, the plan for the remaining rounds, and the draft text of the sections not yet in `SPEC.md`. Start there.

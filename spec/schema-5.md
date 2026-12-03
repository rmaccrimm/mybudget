Schema version 5: the same data as version 4, laid out so SQLite checks the links between rows. No response changes.

The human queries and edits plan files by hand. A hand-deleted transaction once left import rows pointing at nothing, and the plan stopped opening. Version 5 makes SQLite refuse such edits, drops columns that only repeat other data, and gives the tables singular names. In SPEC.md, only 15.8 changed (a version may now change only the layout) and 15.13 is new (version 5 holds the same data as 4). The layout below is this brief's, not the spec's.

Tester: raise `LATEST_VERSION` to 5. Add tests that:
- a version 4 file is upgraded both at startup and by `migrate`
- going 5 → 4 → 5, and 4 → 5 → 4, keeps every object, field and list order the API shows
- `migrate <file> 5` on a version 5 file changes nothing

Don't test table or column names, or anything else about the layout: SPEC doesn't define it. Older tests that assume 4 is the latest version need updating.

Implementer:

1. Table names. `transaction` is an SQL keyword, so `transactions` keeps its name.

   | Version 4 | Version 5 |
   | --- | --- |
   | `plan` | `plan` |
   | `accounts` | `account` |
   | `payees` | `payee` |
   | `category_groups` | `category_group` |
   | `categories` | `category` |
   | `transactions` | `transactions` |
   | `subtransactions` | `subtransaction` |
   | `transaction_imports` | `import_file_transactions` (same columns) |
   | `account_import_ids` | dropped (item 2) |
   | `import_options` | `import_option` |
   | `assignment_history` | `assignment_history` |
   | `category_targets` | `category_target` |
   | `pending_imports` | `pending_file_import` |
   | `fingerprints` | `import_file_hash` |

2. Store each fact once. Drop these, and work them out when the file is read:
   - `account.transfer_payee_id`: the payee whose `transfer_account_id` is the account.
   - `account.payment_category_id`: the category whose `payment_account_id` is the account.
   - `transactions.transfer_account_id`: the account of the transaction that `transfer_transaction_id` names.
   - `account_import_ids`: the `import_id`s of the account's transactions' `import_file_transactions` rows. That is 17.9's definition of the ids an account has had, and 8.6 never moves a transaction to another account.
   - `pending_file_import.transaction_count`: the `STMTTRN` count of the stored file (17.4), which reading the file already parses.
   - `pending_file_import.sha256`: replaced by `import_file_hash_id`, which refers to `import_file_hash`. That table is `(id INTEGER PRIMARY KEY, sha256 TEXT NOT NULL UNIQUE)`, and every pending import's hash is in it (19.4).

3. Ready to Assign becomes a real row, so `category_id` can be a foreign key. The migration adds two seed rows:
   - A category group with id `inflow`, name `Inflow`, hidden and internal, at position 0.
   - A category with id `ready_to_assign`, name `Inflow: Ready to Assign`, in group `inflow`, hidden, at position 0.

   New plan files get the rows too, since a new file is an empty database migrated to the latest version. Keep both ids as constants beside `READY_TO_ASSIGN`, and recognise the rows only by those ids.

   The API doesn't change (7.7). The rows are never listed or returned, and the API can't change or delete them. Saving must never delete them or insert them a second time. A file without them can't be used (15.7).

4. Foreign keys. Every column that holds another row's id `REFERENCES` that row, `DEFERRABLE INITIALLY DEFERRED`, with no `ON DELETE` or `ON UPDATE` action. The human chose no cascades for now; the server deletes dependent rows itself, as it does today.

   | Column | Refers to | Also |
   | --- | --- | --- |
   | `payee.transfer_account_id` | `account` | UNIQUE, nullable |
   | `category.group_id` | `category_group` | |
   | `category.payment_account_id` | `account` | UNIQUE, nullable |
   | `transactions.account_id` | `account` | |
   | `transactions.payee_id` | `payee` | nullable |
   | `transactions.category_id` | `category` | nullable |
   | `transactions.transfer_transaction_id` | `transactions` | UNIQUE, nullable |
   | `subtransaction.transaction_id` | `transactions` | |
   | `subtransaction.category_id` | `category` | |
   | `import_file_transactions.transaction_id` | `transactions` | the primary key |
   | `import_option.account_id` | `account` | |
   | `assignment_history.category_id` | `category` | |
   | `category_target.category_id` | `category` | |
   | `pending_file_import.account_id` | `account` | nullable |
   | `pending_file_import.import_file_hash_id` | `import_file_hash` | |

5. Connections.
   - Every connection that saves runs `PRAGMA foreign_keys = ON` before its transaction begins. Inside a transaction the pragma does nothing.
   - Migrations run with keys off, which is SQLite's default. Never set the pragma inside a migration. Mark migration 5 with rusqlite_migration's `.foreign_key_check()`, so a file whose links don't hold fails its upgrade and is skipped and left as it was (15.7, 15.8).
   - Reading a file runs `PRAGMA foreign_key_check`. If it reports any row, the file is one the server can't use (15.7), and the stderr reason names the table and row. This catches hand edits made with keys off, which is the `sqlite3` tool's default.
   - Keep `check_links` for what keys can't express:
     - the two halves of a transfer name each other
     - a transfer's payee is the other half's account's transfer payee
     - every account has a transfer payee, and every credit account a payment category
     - a split's parts add up to its amount
     - pending files are OFX
     - the seed rows exist

6. CHECK constraints. SQLite enforces these whatever the pragma says, so they catch typos in hand edits. Add one only where the spec already guarantees every stored value. Leave out any you're unsure of rather than refuse data the server can write.
   - Boolean columns hold 0 or 1.
   - Enum columns (account type, cleared, flag colour, target type, statement type) hold only the values the server writes today.
   - Dates satisfy `x IS date(x)` and fall within 3.8's range. Months are real `YYYY-MM` months in 3.8's range.
   - `currency_code` is three uppercase ASCII letters.
   - Names, notes, memos and `file_name` are within 3.9's and 19.1's lengths. `length()` counts characters.
   - `sha256` is 64 lowercase hexadecimal digits.

7. Add `CREATE UNIQUE INDEX ... ON payee (name) WHERE transfer_account_id IS NULL`, which enforces 6.2.

8. Writing. `update` returns an error when its `UPDATE` changes no row, so a lost row can't go unnoticed. Keep the upserts. Never use `INSERT OR REPLACE`, which deletes the old row.

9. Migration 5, in `migrations/05-checked-links/`. Migrations 1 to 4 are fixed by `spec/migrations.sha256`; don't touch them.
   - Up builds the version 5 tables, copies the rows across, drops the old tables, and adds the seed rows.
   - Down rebuilds version 4 exactly:
     - the dropped columns come back from what replaced them
     - `account_import_ids` comes back from the transactions' import rows
     - the seed rows go
     - `transaction_count` is counted from each pending file. Use `down_with_hook` (rusqlite_migration 2.7) to run the server's OFX reader, since SQL can't.
   - Write `up.sql` as the readable statement of the schema. The human reads it, so give each table a short comment.

10. Update the comment at the top of `src/persistence/records.rs` to name version 5.

In your summary, list anything above you didn't do, and why.

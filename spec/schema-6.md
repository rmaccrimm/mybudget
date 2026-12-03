Schema version 6: integer ids for everything except the plan.

The human wants ids that are easy to read and type when querying plan files by hand. SPEC.md changes in four places:
- 3.5: every id except a plan's is a whole number, written as decimal digits.
- 4.5: ids are numbered within each plan, so the same number can name objects in different plans.
- 15.5: an upgrade from version 5 or older changes ids once.
- 15.14 is new: version 6.

Ids are still JSON strings, such as `"17"`; a later round makes them JSON numbers. Ready to Assign's category id stays `"ready_to_assign"` in the API until then.

Tester:
- Raise `LATEST_VERSION` to 6.
- Older tests that check an id's UUID format need updating. A plan's id is still a UUID.
- Older tests that expect another plan's id (4.5), or an id of another kind, to return 404 or 400 need rewriting or deleting: such an id may now name a real object. An id the plan has never had still returns 404 in a path and 400 in a body.
- Add tests that:
  - new objects of each kind get increasing ids within each plan; don't test where they start, since the server keeps some numbers for itself
  - deleted ids aren't reused, even after a restart
  - upgrading a version 5 or older file numbers each kind of object in creation order and keeps every list order
  - going 6 → 5 → 6 gives every object back the id it had

Implementer:

1. Every table except `plan` gets `id INTEGER PRIMARY KEY AUTOINCREMENT`, so a deleted row's id is never handed out again (3.5). The plan keeps its UUID. Every column that refers to another row becomes `INTEGER`, keeping version 5's foreign keys. Tables with no ids in the API keep their own keys: `subtransaction`, `category_target`, `import_file_transactions`, `import_option`. `import_file_hash` already has integer ids.

2. Fixed rows, created by migration 6, with constants in the code:
   - category group 1: `Inflow`, version 5's seed group
   - category group 2: `Credit Card Payments`. The migration creates it now; creating a plan no longer does.
   - category 1: Ready to Assign

   User groups start at 3 and user categories at 2. The API keeps hiding groups 1 and category 1 (7.7), and shows Ready to Assign's id as `"ready_to_assign"`. Saving must never delete the fixed rows or insert them a second time.

3. Order. Drop `position` where it only records creation order, and list by `id` instead: `account`, `payee`, `transactions`, `assignment_history`, `pending_file_import`. Keep it on `category_group` and `category`, which clients move (7.9, 7.10), and in the keys of `subtransaction` and `category_target`.

4. Hold ids as integers in the model and format them only at the API's edge, so the next round only changes that edge.
   - New ids come from a counter for each kind of object, read from `sqlite_sequence` when the file is loaded.
   - In a path or body, an id that isn't plain decimal digits naming one of the plan's objects of that kind is one the plan doesn't have: 404 in a path, 400 in a body (3.4).

5. Migration 6, in `migrations/06-integer-ids/`. Migrations 1 to 5 stay as they are.
   - Up numbers each kind's rows in `position` order, which is creation order, after the fixed rows. It rewrites every link with the mapping (window functions and temporary tables will do) and sets `sqlite_sequence`.
   - Up keeps ids that a file migrated down from version 6 already has. If every id of a kind, other than the fixed rows, is decimal digits, those numbers are kept.
   - Down writes each id as decimal digits into version 5's text columns. It gives the fixed rows version 5's ids back (`inflow`, `ready_to_assign`) and rebuilds `position` from id order. Going back up then restores every id exactly (15.9).

6. Update the comment at the top of `src/persistence/records.rs`, and the comments in `up.sql`.

In your summary, list anything above you didn't do, and why.

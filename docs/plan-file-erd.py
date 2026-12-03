"""Builds a Graphviz ER diagram of a MyBudget plan file from its live schema."""
import html
import sqlite3
import sys

db, out = sys.argv[1], sys.argv[2]
conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)

ORDER = [
    "plan", "category_group", "category", "category_target", "assignment_history",
    "account", "payee", "transactions", "subtransaction", "import_file_transactions",
    "import_option", "pending_file_import", "import_file_hash",
]
tables = [
    r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )
]
ORDER = [t for t in ORDER if t in tables] + [t for t in tables if t not in ORDER]


def columns(table):
    """(name, type, not null, part of the primary key) for each column."""
    return [
        (name, ctype, bool(notnull), bool(pk))
        for _, name, ctype, notnull, _, pk in conn.execute(f"PRAGMA table_info({table})")
    ]


def primary_key(table):
    return [name for name, _, _, pk in columns(table) if pk]


def unique_indexes(table):
    """(columns, rule) for each unique index: UNIQUE columns and constraints and
    CREATE UNIQUE INDEX. `rule` is None for a plain index on one column, and
    otherwise how the schema states it, for a footer row under the table. An
    expression in an index has no column name, so its columns list holds None."""
    found = []
    for _, index, unique, origin, partial in conn.execute(f"PRAGMA index_list({table})"):
        if not unique or origin == "pk":
            continue
        cols = [r[2] for r in conn.execute(f"PRAGMA index_info({index})")]
        if len(cols) == 1 and cols[0] is not None and not partial:
            found.append((cols, None))
            continue
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='index' AND name=?", (index,)
        ).fetchone()[0]
        if sql:  # CREATE UNIQUE INDEX: keep what follows the table's name.
            rule = "UNIQUE " + " ".join(sql.split(f" {table} ", 1)[1].split())
        else:  # A UNIQUE constraint on several columns.
            rule = f"UNIQUE ({', '.join(cols)})"
        found.append((cols, rule))
    return found


def unique_sets(table):
    """Each set of columns that is unique as a whole, the primary key included."""
    sets = [cols for cols, _ in unique_indexes(table)]
    pk = primary_key(table)
    if pk:
        sets.append(pk)
    return sets


# (parent, parent column, child, child column) for each declared foreign key.
# A REFERENCES clause with no column names the parent's primary key.
LINKS = []
for t in tables:
    for _, _, parent, frm, to, *_ in conn.execute(f"PRAGMA foreign_key_list({t})"):
        LINKS.append((parent, to or primary_key(parent)[0], t, frm))
FK = {(child, cc) for _, _, child, cc in LINKS}
# Columns unique on their own; other unique indexes get a footer row.
UNIQUE = {(t, cols[0]) for t in tables for cols, rule in unique_indexes(t) if rule is None}

HEAD_BG, HEAD_FG = "#26215C", "#FFFFFF"
ROW_A, ROW_B, BORDER = "#FFFFFF", "#F4F3FB", "#534AB7"
KEY_FG = {"PK": "#993C1D", "FK": "#0F6E56", "UK": "#5F5E5A"}


def label(table):
    cols = conn.execute(f"PRAGMA table_info({table})").fetchall()
    rows = [
        f'<TR><TD COLSPAN="3" BGCOLOR="{HEAD_BG}" CELLPADDING="7">'
        f'<FONT COLOR="{HEAD_FG}" POINT-SIZE="15"><B>{table}</B></FONT></TD></TR>'
    ]
    for i, (_, name, ctype, notnull, _, pk) in enumerate(cols):
        keys = []
        if pk:
            keys.append("PK")
        if (table, name) in FK:
            keys.append("FK")
        if (table, name) in UNIQUE and not pk:
            keys.append("UK")
        key = " ".join(
            f'<FONT COLOR="{KEY_FG[k]}"><B>{k}</B></FONT>' for k in keys
        ) or " "
        bg = ROW_A if i % 2 == 0 else ROW_B
        nullable = "" if notnull or pk else "?"
        rows.append(
            f'<TR><TD BGCOLOR="{bg}" ALIGN="LEFT" PORT="{name}_l">{key}</TD>'
            f'<TD BGCOLOR="{bg}" ALIGN="LEFT">{html.escape(name)}</TD>'
            f'<TD BGCOLOR="{bg}" ALIGN="LEFT" PORT="{name}_r">'
            f'<FONT COLOR="#5F5E5A">{ctype.lower()}{nullable}</FONT></TD></TR>'
        )
    for _, rule in unique_indexes(table):
        if rule:
            rows.append(
                f'<TR><TD COLSPAN="3" ALIGN="LEFT" BGCOLOR="{ROW_A}">'
                f'<FONT COLOR="{KEY_FG["UK"]}" POINT-SIZE="10">{html.escape(rule, quote=False)}</FONT></TD></TR>'
            )
    return (
        f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="5" '
        f'COLOR="{BORDER}">' + "".join(rows) + "</TABLE>>"
    )


ONE, ZERO_ONE, MANY = "teetee", "teeodot", "crowodot"


def edge_ends(child, column):
    """The parent's end and the child's end of a link, from the child column:
    a nullable column may name no parent, and a column unique on its own
    names each parent at most once."""
    info = {name: (notnull, pk) for name, _, notnull, pk in columns(child)}
    notnull, pk = info[column]
    parent_end = ONE if notnull or pk else ZERO_ONE
    child_end = ZERO_ONE if [column] in unique_sets(child) else MANY
    return parent_end, child_end


lines = [
    "digraph plan_file {",
    '  graph [rankdir=LR, splines=spline, nodesep=0.5, ranksep=1.3, pad=0.4, '
    'bgcolor="white", fontname="Helvetica"];',
    '  node [shape=plaintext, fontname="Helvetica", fontsize=12];',
    '  edge [color="#5F5E5A", penwidth=1.2, arrowsize=0.9, dir=both];',
]
for t in ORDER:
    lines.append(f"  {t} [label={label(t)}];")
for p, pc, c, cc in LINKS:
    pend, cend = edge_ends(c, cc)
    # A table's link to itself loops on its right edge, clear of other tables.
    head = f"{c}:{cc}_r:e" if p == c else f"{c}:{cc}_l"
    tail = f"{p}:{pc}_r:e" if p == c else f"{p}:{pc}_r"
    lines.append(
        f'  {tail} -> {head} [arrowtail={pend}, arrowhead={cend}];'
    )
lines.append(
    '  legend [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="5" COLOR="#B4B2A9">'
    '<TR><TD ALIGN="LEFT"><B>Legend</B></TD></TR>'
    f'<TR><TD ALIGN="LEFT"><FONT COLOR="{KEY_FG["PK"]}"><B>PK</B></FONT> primary key   '
    f'<FONT COLOR="{KEY_FG["FK"]}"><B>FK</B></FONT> refers to another table   '
    f'<FONT COLOR="{KEY_FG["UK"]}"><B>UK</B></FONT> unique; grey rows under a table are unique indexes over several columns or only some rows</TD></TR>'
    '<TR><TD ALIGN="LEFT">type? = may be NULL</TD></TR>'
    '<TR><TD ALIGN="LEFT">Line ends: bar = exactly one, circle+bar = zero or one, circle+crow = zero or many</TD></TR>'
    '<TR><TD ALIGN="LEFT">Links are FOREIGN KEY constraints, read from the file, checked at commit (DEFERRABLE INITIALLY DEFERRED), with no cascades</TD></TR>'
    '<TR><TD ALIGN="LEFT">SQLite checks them only on connections with PRAGMA foreign_keys = ON; the server also runs PRAGMA foreign_key_check when it loads the file</TD></TR>'
    '<TR><TD ALIGN="LEFT">Fixed rows the migration creates: category_group 1 (Inflow) and 2 (Credit Card Payments), and category 1 (Ready to Assign)</TD></TR>'
    '<TR><TD ALIGN="LEFT">The API never lists category_group 1 or category 1</TD></TR>'
    '<TR><TD ALIGN="LEFT">Integer ids are AUTOINCREMENT: sqlite_sequence (not drawn) holds each table\'s highest id, so a deleted id is never handed out again</TD></TR>'
    '<TR><TD ALIGN="LEFT">transactions.transfer_transaction_id is the id of the transfer\'s other half, which points back</TD></TR>'
    "</TABLE>>];"
)
lines.append("  { rank=same; plan; legend; }")
lines.append("}")
with open(out, "w") as f:
    f.write("\n".join(lines) + "\n")

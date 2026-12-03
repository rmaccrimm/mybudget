"""Builds a Graphviz ER diagram of a MyBudget plan file from its live schema."""
import html
import sqlite3
import sys

db, out = sys.argv[1], sys.argv[2]
conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)

ORDER = [
    "plan", "category_groups", "categories", "category_targets", "assignment_history",
    "accounts", "payees", "transactions", "subtransactions", "transaction_imports",
    "account_import_ids", "import_options", "pending_imports", "fingerprints",
]
tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
ORDER += [t for t in tables if t not in ORDER]

FK = {
    ("accounts", "transfer_payee_id"), ("accounts", "payment_category_id"),
    ("payees", "transfer_account_id"), ("categories", "group_id"),
    ("categories", "payment_account_id"), ("transactions", "account_id"),
    ("transactions", "payee_id"), ("transactions", "category_id"),
    ("transactions", "transfer_account_id"), ("transactions", "transfer_transaction_id"),
    ("subtransactions", "transaction_id"), ("subtransactions", "category_id"),
    ("transaction_imports", "transaction_id"), ("account_import_ids", "account_id"),
    ("import_options", "account_id"), ("assignment_history", "category_id"),
    ("category_targets", "category_id"), ("pending_imports", "account_id"),
}
UNIQUE = {(t, "position") for t in tables} | {
    ("import_options", c) for c in ("type", "bank_id", "account_number")
}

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
    return (
        f'<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="5" '
        f'COLOR="{BORDER}">' + "".join(rows) + "</TABLE>>"
    )


ONE, ZERO_ONE, MANY = "teetee", "teeodot", "crowodot"
# (parent, parent column, child, child column, parent end, child end, style)
EDGES = [
    ("category_groups", "id", "categories", "group_id", ONE, MANY, "solid"),
    ("accounts", "transfer_payee_id", "payees", "id", ONE, ONE, "solid"),
    ("accounts", "payment_category_id", "categories", "payment_account_id", ZERO_ONE, ZERO_ONE, "solid"),
    ("accounts", "id", "transactions", "account_id", ONE, MANY, "solid"),
    ("accounts", "id", "transactions", "transfer_account_id", ZERO_ONE, MANY, "solid"),
    ("payees", "id", "transactions", "payee_id", ZERO_ONE, MANY, "solid"),
    ("categories", "id", "transactions", "category_id", ZERO_ONE, MANY, "solid"),
    ("transactions", "id", "subtransactions", "transaction_id", ONE, MANY, "solid"),
    ("categories", "id", "subtransactions", "category_id", ZERO_ONE, MANY, "solid"),
    ("transactions", "id", "transaction_imports", "transaction_id", ONE, ZERO_ONE, "solid"),
    ("accounts", "id", "account_import_ids", "account_id", ONE, MANY, "solid"),
    ("accounts", "id", "import_options", "account_id", ONE, MANY, "solid"),
    ("accounts", "id", "pending_imports", "account_id", ZERO_ONE, MANY, "solid"),
    ("categories", "id", "assignment_history", "category_id", ONE, MANY, "solid"),
    ("categories", "id", "category_targets", "category_id", ONE, MANY, "solid"),
    ("transaction_imports", "import_id", "account_import_ids", "import_id", "none", "none", "dashed"),
    ("pending_imports", "sha256", "fingerprints", "sha256", "none", "none", "dashed"),
]

lines = [
    "digraph plan_file {",
    '  graph [rankdir=LR, splines=spline, nodesep=0.5, ranksep=1.3, pad=0.4, '
    'bgcolor="white", fontname="Helvetica"];',
    '  node [shape=plaintext, fontname="Helvetica", fontsize=12];',
    '  edge [color="#5F5E5A", penwidth=1.2, arrowsize=0.9, dir=both];',
]
for t in ORDER:
    lines.append(f"  {t} [label={label(t)}];")
for p, pc, c, cc, pend, cend, style in EDGES:
    # A table's link to itself loops on its right edge, clear of other tables.
    head = f"{c}:{cc}_r:e" if p == c else f"{c}:{cc}_l"
    tail = f"{p}:{pc}_r:e" if p == c else f"{p}:{pc}_r"
    lines.append(
        f'  {tail} -> {head} [arrowtail={pend}, arrowhead={cend}, style={style}];'
    )
lines.append(
    '  legend [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="5" COLOR="#B4B2A9">'
    '<TR><TD ALIGN="LEFT"><B>Legend</B></TD></TR>'
    f'<TR><TD ALIGN="LEFT"><FONT COLOR="{KEY_FG["PK"]}"><B>PK</B></FONT> primary key   '
    f'<FONT COLOR="{KEY_FG["FK"]}"><B>FK</B></FONT> refers to another table   '
    f'<FONT COLOR="{KEY_FG["UK"]}"><B>UK</B></FONT> unique</TD></TR>'
    '<TR><TD ALIGN="LEFT">type? = may be NULL</TD></TR>'
    '<TR><TD ALIGN="LEFT">Line ends: bar = exactly one, circle+bar = zero or one, circle+crow = zero or many</TD></TR>'
    '<TR><TD ALIGN="LEFT">Dashed = rows share a value; not checked by the server</TD></TR>'
    '<TR><TD ALIGN="LEFT">No FOREIGN KEY constraints are declared; links are checked when the server loads the file</TD></TR>'
    '<TR><TD ALIGN="LEFT">category_id may also be the text ready_to_assign</TD></TR>'
    '<TR><TD ALIGN="LEFT">transactions.transfer_transaction_id is the id of the transfer\'s other half, which points back</TD></TR>'
    "</TABLE>>];"
)
lines.append("  { rank=same; plan; legend; }")
lines.append("}")
with open(out, "w") as f:
    f.write("\n".join(lines) + "\n")

"""SQLite vs MySQL 8 schema parity checker (WP C07, stdlib only).

Compares tables, column names, nullability, and primary keys between the Stage A
SQLite DDL (loaded into an in-memory SQLite DB) and app/db/schema_mysql8.sql
(parsed structurally without requiring a live MySQL server).
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import sqlite3
from typing import Any


DB_DIR = Path(__file__).resolve().parent
DEFAULT_MYSQL_DDL = DB_DIR / "schema_mysql8.sql"
DEFAULT_SQLITE_DDL = DB_DIR / "migrations" / "0001_initial_sqlite.sql"

_RE_MYSQL_TABLE = re.compile(
    r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?`?([a-zA-Z0-9_]+)`?\s*\((.*?)\)\s*ENGINE=",
    re.DOTALL | re.IGNORECASE,
)
_RE_PK = re.compile(r"PRIMARY\s+KEY\s*\(([^)]+)\)", re.IGNORECASE)


@dataclass
class TableSchema:
    name: str
    columns: dict[str, bool] = field(default_factory=dict)  # col -> not_null
    pk: list[str] = field(default_factory=list)


def _split_ddl_items(body: str) -> list[str]:
    items: list[str] = []
    buf: list[str] = []
    depth = 0
    for line in body.splitlines():
        if line.strip().startswith("--"):
            continue
        for ch in line:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth = max(0, depth - 1)
            if ch == "," and depth == 0:
                part = "".join(buf).strip()
                if part:
                    items.append(part)
                buf = []
            else:
                buf.append(ch)
        buf.append(" ")
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def parse_mysql_ddl(sql: str) -> dict[str, TableSchema]:
    tables: dict[str, TableSchema] = {}
    for m in _RE_MYSQL_TABLE.finditer(sql):
        tname = m.group(1)
        body = m.group(2)
        ts = TableSchema(name=tname)
        for item in _split_ddl_items(body):
            line = " ".join(item.split())
            if not line:
                continue
            up = line.upper()
            if up.startswith("PRIMARY KEY"):
                pm = _RE_PK.search(line)
                if pm:
                    ts.pk = [c.strip(" `") for c in pm.group(1).split(",")]
                continue
            if up.startswith(("KEY ", "UNIQUE ", "CONSTRAINT ", "FOREIGN ", "INDEX ")):
                continue
            col = line.split()[0].strip("`")
            not_null = "NOT NULL" in up
            ts.columns[col] = not_null
        tables[tname] = ts
    return tables


def inspect_sqlite_ddl(sql: str) -> dict[str, TableSchema]:
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(sql)
        tables: dict[str, TableSchema] = {}
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        for (tname,) in rows:
            ts = TableSchema(name=tname)
            pk_pairs: list[tuple[int, str]] = []
            for _cid, cname, _ctype, notnull, _dflt, pk_ord in conn.execute(f"PRAGMA table_info({tname})"):
                ts.columns[cname] = bool(notnull) or bool(pk_ord)
                if pk_ord:
                    pk_pairs.append((int(pk_ord), cname))
            pk_pairs.sort()
            ts.pk = [c for _o, c in pk_pairs]
            tables[tname] = ts
        return tables
    finally:
        conn.close()


def compare_schemas(sqlite_tables: dict[str, TableSchema], mysql_tables: dict[str, TableSchema]) -> dict[str, Any]:
    s_names = set(sqlite_tables)
    m_names = set(mysql_tables)
    only_sqlite = sorted(s_names - m_names)
    only_mysql = sorted(m_names - s_names)
    shared = sorted(s_names & m_names)

    column_diffs: list[dict[str, Any]] = []
    pk_diffs: list[dict[str, Any]] = []
    for t in shared:
        st = sqlite_tables[t]
        mt = mysql_tables[t]
        only_s_cols = sorted(set(st.columns) - set(mt.columns))
        only_m_cols = sorted(set(mt.columns) - set(st.columns))
        null_diff = [
            {"column": c, "sqlite_not_null": st.columns[c], "mysql_not_null": mt.columns[c]}
            for c in sorted(set(st.columns) & set(mt.columns))
            if st.columns[c] != mt.columns[c]
        ]
        if only_s_cols or only_m_cols or null_diff:
            column_diffs.append({
                "table": t,
                "only_sqlite": only_s_cols,
                "only_mysql": only_m_cols,
                "nullability_diff": null_diff,
            })
        if st.pk != mt.pk:
            pk_diffs.append({"table": t, "sqlite_pk": st.pk, "mysql_pk": mt.pk})

    return {
        "sqlite_table_count": len(s_names),
        "mysql_table_count": len(m_names),
        "shared_tables": len(shared),
        "only_sqlite_tables": only_sqlite,
        "only_mysql_tables": only_mysql,
        "column_diffs": column_diffs,
        "pk_diffs": pk_diffs,
        "parity_exact": not (only_sqlite or only_mysql or column_diffs or pk_diffs),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare SQLite DDL vs MySQL 8 DDL (WP C07).")
    parser.add_argument("--sqlite-ddl", type=Path, default=DEFAULT_SQLITE_DDL)
    parser.add_argument("--mysql-ddl", type=Path, default=DEFAULT_MYSQL_DDL)
    parser.add_argument("--fail-on-diff", action="store_true")
    args = parser.parse_args(argv)
    rep = compare_schemas(
        inspect_sqlite_ddl(args.sqlite_ddl.read_text(encoding="utf-8")),
        parse_mysql_ddl(args.mysql_ddl.read_text(encoding="utf-8")),
    )
    print(json.dumps(rep, indent=2, sort_keys=True))
    return 1 if (args.fail_on_diff and not rep["parity_exact"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Render the permission matrix of app/api/permissions.json as a markdown table.
Usage: python3 -I app/tools/render_matrix.py            -> prints the table
       python3 -I app/tools/render_matrix.py --write    -> replaces the block between the MATRIX markers in app/docs/API_CONVENTIONS.md"""
import json, pathlib, re, sys

APP = pathlib.Path(__file__).resolve().parent.parent


def render():
    p = json.loads((APP / "api" / "permissions.json").read_text(encoding="utf-8"))
    lines = ["| permission | " + " | ".join(p["roles"]) + " |", "|---|" + "---|" * len(p["roles"])]
    for perm, row in p["matrix"].items():
        lines.append("| `%s` | " % perm + " | ".join(row) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    table = render()
    if "--write" in sys.argv:
        doc = APP / "docs" / "API_CONVENTIONS.md"
        text = doc.read_text(encoding="utf-8")
        new, n = re.subn(r"(<!--MATRIX:BEGIN-->\n).*?(\n<!--MATRIX:END-->)", lambda m: m.group(1) + table + m.group(2), text, flags=re.S)
        assert n == 1, "marker block not found exactly once"
        doc.write_text(new, encoding="utf-8")
        print("matrix written:", table.count("\n") - 1, "rows")
    else:
        print(table)

"""Deterministic checks. Uses AST when the full file is available, regex otherwise."""
import ast
import re

from diff_parser import new_lines

MAX_FUNC_LINES = 50
MESSAGES = {
    "bare-except": ("WARN", "Bare except hides every error, including Ctrl+C.", "except Exception as exc:"),
    "unused-import": ("INFO", "Imported name is never used.", "Delete this import."),
    "secret": ("CRITICAL", "Hardcoded secret. Rotate it and load it from the environment.", 'os.environ["SECRET_NAME"]'),
    "eval": ("CRITICAL", "eval/exec can run arbitrary code.", "ast.literal_eval(value)  # literals only"),
    "mutable-default": ("WARN", "Mutable default is shared between calls.", "def f(items=None):\n    items = [] if items is None else items"),
    "long-function": ("INFO", f"Function exceeds {MAX_FUNC_LINES} lines.", "Split it into smaller helpers."),
    "sql-injection": ("CRITICAL", "SQL built by string formatting allows injection.", 'cursor.execute("SELECT ... WHERE name = ?", (name,))'),
}
SECRET = re.compile(r"""(?i)\w*(password|passwd|secret|token|api_?key)\w*\s*=\s*["'][^"']{6,}["']|\bsk-[A-Za-z0-9_-]{16,}|\bAKIA[0-9A-Z]{16}""")
SQL = re.compile(r"""(?i)\b(select\b.+\bfrom|insert\s+into|update\b.+\bset|delete\s+from)\b.*(["']\s*[%+]|\{|\.format\()""")
FALLBACK = {"bare-except": r"^\s*except\s*:", "eval": r"(?<![\w.])(eval|exec)\(",
            "mutable-default": r"def \w+\(.*=\s*(\[\]|\{\}|set\(\))"}


def finding(file, line, category, severity=None, message=None, fix=None, source="STATIC"):
    d = MESSAGES.get(category, ("INFO", "", ""))
    return {"file": file, "line": line, "category": category, "severity": severity or d[0],
            "message": message or d[1], "fix": d[2] if fix is None else fix, "source": source}


def _ast_hits(tree, source):
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    exported = set(re.findall(r"""["'](\w+)["']""", source)) if "__all__" in source else set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ExceptHandler) and n.type is None:
            yield n.lineno, "bare-except"
        elif isinstance(n, (ast.Import, ast.ImportFrom)) and getattr(n, "module", "") != "__future__":
            for a in n.names:
                name = a.asname or a.name.split(".")[0]
                if name != "*" and name not in used | exported:
                    yield n.lineno, "unused-import"
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("eval", "exec"):
            yield n.lineno, "eval"
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in n.args.defaults + n.args.kw_defaults:
                if isinstance(d, (ast.List, ast.Dict, ast.Set)):
                    yield d.lineno, "mutable-default"
            if n.end_lineno - n.lineno + 1 > MAX_FUNC_LINES:
                yield range(n.lineno, n.end_lineno + 1), "long-function"


def run_static(files: list[dict], sources: dict) -> list[dict]:
    results = {}
    for f in files:
        path = f["path"]
        if not path.endswith(".py"):
            added = {n: r["text"] for n, r in new_lines(f).items() if r["t"] == "+"}
            checks, tree = {}, None
        else:
            added = {n: r["text"] for n, r in new_lines(f).items() if r["t"] == "+"}
            try:
                tree = ast.parse(sources[path])
                checks = {}
            except (KeyError, SyntaxError, ValueError):
                tree, checks = None, FALLBACK
        hits = []
        if tree:
            for where, cat in _ast_hits(tree, sources[path]):
                span = where if isinstance(where, range) else [where]
                if line := next((n for n in span if n in added), None):
                    hits.append((line, cat))
        for n, text in added.items():
            if text.lstrip().startswith("#"):
                continue
            if SECRET.search(text):
                hits.append((n, "secret"))
            if SQL.search(text):
                hits.append((n, "sql-injection"))
            hits += [(n, c) for c, rx in checks.items() if re.search(rx, text)]
        for line, cat in hits:
            results[(path, line, cat)] = finding(path, line, cat)
    return list(results.values())

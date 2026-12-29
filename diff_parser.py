"""Unified diff -> [{path, hunks:[{header, lines:[{t, old, new, text}]}]}]"""
import difflib
import re

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)")


def parse_diff(text: str) -> list[dict]:
    files, cur, hunk = [], None, None
    old = new = left_old = left_new = 0
    old_path = ""
    for line in text.splitlines():
        if hunk and (left_old > 0 or left_new > 0):  # inside a hunk: trust the @@ counts
            tag, body = line[:1] or " ", line[1:]
            if tag == "\\":
                continue
            row = {"t": tag, "old": None, "new": None, "text": body}
            if tag != "+":
                row["old"], old, left_old = old, old + 1, left_old - 1
            if tag != "-":
                row["new"], new, left_new = new, new + 1, left_new - 1
            hunk["lines"].append(row)
        elif line.startswith("--- "):
            old_path = line[4:].split("\t")[0]
        elif line.startswith("+++ "):
            path = line[4:].split("\t")[0]
            path = old_path if path == "/dev/null" else path
            cur = {"path": re.sub(r"^[ab]/", "", path), "hunks": []}
            files.append(cur)
        elif (m := HUNK.match(line)) and cur:
            old, new = int(m[1]), int(m[3])
            left_old = int(m[2]) if m[2] is not None else 1
            left_new = int(m[4]) if m[4] is not None else 1
            hunk = {"header": m[5], "lines": []}
            cur["hunks"].append(hunk)
    return files


def make_diff(old: str, new: str, path: str = "file.py") -> str:
    out = list(difflib.unified_diff(old.splitlines(), new.splitlines(),
                                    f"a/{path}", f"b/{path}", lineterm=""))
    src = new.splitlines()
    for i, line in enumerate(out):  # add the enclosing def/class to each hunk header
        if m := HUNK.match(line):
            for prev in reversed(src[:int(m[3])]):
                if re.match(r"\s*(async def|def|class) ", prev):
                    out[i] = f"{line} {prev.strip()}"
                    break
    return "\n".join(out)


def new_lines(file: dict) -> dict:
    """Every line number that exists on the new side of the diff."""
    return {r["new"]: r for h in file["hunks"] for r in h["lines"] if r["new"] is not None}

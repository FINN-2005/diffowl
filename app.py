"""DiffOwl server: python app.py, then open http://localhost:8000"""
import subprocess
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from diff_parser import make_diff, parse_diff
from reviewer import review
from samples import SAMPLES

app = FastAPI(title="DiffOwl")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
ROOT = Path(__file__).parent


class Request(BaseModel):
    mode: Literal["diff", "pair", "folder"] = "diff"
    backend: Literal["mock", "ollama", "api"] = "mock"
    diff: str = ""
    old: str = ""
    new: str = ""
    path: str = "file.py"


def tokens(text):
    return len(text) // 4  # common rough estimate: 4 characters per token


def git(folder, *args):
    run = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True,
                         encoding="utf-8", errors="replace", timeout=30)
    if run.returncode:
        raise HTTPException(400, run.stderr.strip()[:300] or "git failed")
    return run.stdout


@app.get("/")
def home():
    return FileResponse(ROOT / "templates" / "index.html")


@app.get("/api/samples")
def samples():
    return SAMPLES


@app.post("/api/review")
def api_review(req: Request):
    sources = {}
    if req.mode == "pair":
        diff, sources = make_diff(req.old, req.new, req.path), {req.path: req.new}
    elif req.mode == "folder":
        if not Path(req.path).is_dir():
            raise HTTPException(400, "Folder not found")
        top = git(req.path, "rev-parse", "--show-toplevel").strip()
        diff = git(top, "-c", "core.quotePath=false", "diff", "--no-ext-diff", "--no-textconv", "--no-color",
                   "--src-prefix=a/", "--dst-prefix=b/", "HEAD")
    else:
        diff = req.diff
    files = parse_diff(diff)
    if not files:
        raise HTTPException(400, "No changes found. Provide a unified diff with ---, +++ and @@ lines.")
    if req.mode == "folder":
        for f in files:
            target = Path(top) / f["path"]
            if target.is_file() and not target.is_symlink():
                sources[f["path"]] = target.read_text(encoding="utf-8", errors="replace")
    result = review(files, sources, req.backend)
    saved = None
    if sources and all(f["path"] in sources for f in files):
        full = sum(tokens(s) for s in sources.values())
        saved = {"diff": tokens(diff), "full": full, "percent": round(100 * (1 - tokens(diff) / max(full, 1)), 1)}
    return {**result, "files": files, "tokens": saved}


@app.get("/api/eval")
def evaluate():
    totals = {"static": [0, 0, 0], "hybrid": [0, 0, 0]}  # true pos, false pos, false neg
    dropped, diff_tokens, full_tokens = 0, 0, 0
    for s in SAMPLES:
        diff = make_diff(s["old"], s["new"], s["path"])
        out = review(parse_diff(diff), {s["path"]: s["new"]}, "mock")
        truth = set(s["expected"])
        for name, keep in (("static", {"STATIC"}), ("hybrid", {"STATIC", "AI"})):
            got = {(f["line"], f["category"]) for f in out["findings"] if f["source"] in keep}
            for i, n in enumerate((len(got & truth), len(got - truth), len(truth - got))):
                totals[name][i] += n
        dropped += out["dropped"]
        diff_tokens += tokens(diff)
        full_tokens += tokens(s["new"])
    rows = {k: {"tp": tp, "fp": fp, "fn": fn, "precision": round(100 * tp / max(tp + fp, 1), 1),
                "recall": round(100 * tp / max(tp + fn, 1), 1)} for k, (tp, fp, fn) in totals.items()}
    return {**rows, "dropped": dropped, "savings": round(100 * (1 - diff_tokens / full_tokens), 1)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)

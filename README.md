# DiffOwl
Local AI-style diff reviewer. Python 3.10+.

```bash
pip install -r requirements.txt     # needs internet once
python app.py                       # or: python -m uvicorn app:app --port 8000
```
Open http://localhost:8000

## Backends
- **Mock** (default): offline regex heuristics, not a real LLM. It injects one fake comment to demonstrate the validator.
- **Ollama**: run `ollama pull llama3`. Override the model with `OLLAMA_MODEL`.
- **API**: set `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` (optional `DIFFOWL_MODEL`, `DIFFOWL_API_URL` as the full endpoint). This sends your diff to that service.

A failed backend falls back to mock and says so.

## Pipeline (for the viva)
diff_parser -> static_checks (AST/regex) -> reviewer (LLM or mock) -> line validator -> dedupe -> UI

## Limits
- Pasted diffs have no full file: regex checks only, no unused-import or long-function, no token savings.
- Git folder mode reviews tracked changes against HEAD (`git add` new files first).
- Token counts are estimated at 4 characters each.
- The validator proves a line exists, not that the comment is correct.
- Benchmark: 4 hand-made samples, so not evidence of general accuracy.

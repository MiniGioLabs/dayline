# dayline — one line a day, your life in lines

Write one line every day. Look back at past years. Watch your life unfold.

## Run

```bash
cd dayline
uv sync
PYTHONPATH=. uv run uvicorn main:app --host 0.0.0.0 --port 8080
```

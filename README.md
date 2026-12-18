# Link Shortener & Access Control System

A FastAPI + SQLite backend that turns URLs into short links. It limits how fast each client can create links (anti-spam), records every visit, and shows link insights.

## Run locally

Requires Python 3.10+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000/docs** for the interactive Swagger UI.
Run the tests with `pytest -q`.

| Env var       | Default    | Purpose                                                          |
|---------------|------------|------------------------------------------------------------------|
| `DB_PATH`     | `links.db` | SQLite file location                                             |
| `TRUST_PROXY` | `false`    | Use `X-Forwarded-For` as client IP (only behind a trusted proxy) |

## API

| Method | Endpoint                  | Description                              | Responses                 |
|--------|---------------------------|------------------------------------------|---------------------------|
| POST   | `/api/links`              | Create a short link (rate-limited)       | 201, 409, 422, 429        |
| GET    | `/{code}`                 | Redirect to original URL + record visit  | 302, 404                  |
| GET    | `/api/links/{code}/stats` | Original URL, created time, clicks, recent visits | 200, 404         |

```bash
# Auto-generated code
curl -X POST localhost:8000/api/links -H "Content-Type: application/json" \
     -d '{"url": "https://example.com/very/long/page"}'

# Custom code
curl -X POST localhost:8000/api/links -H "Content-Type: application/json" \
     -d '{"url": "https://example.com", "custom_code": "summer-sale"}'

# Visit (shows the 302 redirect)
curl -i localhost:8000/summer-sale

# Insights
curl localhost:8000/api/links/summer-sale/stats
```

Example stats response:
```json
{
  "short_code": "summer-sale",
  "original_url": "https://example.com/",
  "created_at": "2026-12-18T10:00:00+05:30",
  "total_clicks": 3,
  "last_accessed_at": "2026-12-18T10:05:12+05:30",
  "recent_visits": ["2026-12-18T10:05:12+05:30", "..."]
}
```

When the limit is hit (6th create within 60s from one IP):
```
HTTP 429  Retry-After: 42
{"detail": "Too many links created. Slow down and retry in 42 seconds."}
```

## Project structure

```
app/
  main.py          # routes: create, redirect, stats
  database.py      # sqlite3 connection, schema, per-request dependency
  rate_limiter.py  # hand-written sliding-window limiter + client IP detection
  schemas.py       # Pydantic request/response models and validation
tests/test_api.py  # 17 tests covering all requirements and edge cases
```

## Design decisions

**Rate limiting (no third-party libraries).** The limiter uses a sliding window log: each IP maps to a `deque` of timestamps from the last 60 seconds. A request is rejected when 5 timestamps are already in the window. The wait time is `60 − (now − oldest timestamp)`, rounded up, and is returned both in the message and in the `Retry-After` header.
- A sliding window is used instead of a fixed window, so a burst at a minute boundary can't squeeze in 10 links.
- A `threading.Lock` makes it safe across FastAPI's worker threads. `time.monotonic` means changes to the system clock don't affect it.
- Clients with no requests in the last window are swept out once per window, so memory stays bounded.
- It is attached as a dependency **only** on `POST /api/links`, so redirects and stats can never be blocked.
- Every creation *attempt* counts, including rejected ones (invalid URL or name already taken). Otherwise a bot could hammer the endpoint for free.

**Short codes.** Generated codes are 7 random base62 characters from `secrets`, giving about 3.5 trillion possible codes. They are random rather than sequential, so links can't be enumerated. If a generated code already exists, the insert is retried.

**Uniqueness is enforced by the database.** `short_code` has a `UNIQUE` constraint. The code inserts directly and catches `IntegrityError` instead of checking first and inserting afterwards, so two requests racing for the same custom name can't both succeed. The loser gets **409 Conflict**.

**Validation (422).**
- URLs must be absolute `http`/`https` (Pydantic `HttpUrl`), which rejects `javascript:`, `ftp:` and malformed input.
- Custom names must be 3–32 characters of `[A-Za-z0-9_-]`, which keeps them URL-safe.
- Reserved words (`api`, `docs`, …) are blocked so they can't shadow real routes.

**Tracking.**
- Each redirect increments `click_count`, sets `last_accessed_at` and inserts a row into `visits`, all in **one transaction**, so the counts stay consistent.
- `click_count` is stored on the link, so the total doesn't require a `COUNT(*)` query.
- Recent visits (the last 10) come from an indexed query.
- The redirect is a **302** rather than a 301. Browsers cache 301 redirects, which would skip the server and lose visit tracking.

**Other.**
- Browser prefetch requests (`Sec-Purpose: prefetch`, sent while a URL is typed in the address bar) are redirected but not counted, so one real visit is never recorded twice.
- Unknown codes return 404 on both the redirect and stats routes.
- Timestamps are ISO-8601 in India Standard Time (`+05:30` offset included, so they are unambiguous).
- SQLite runs in WAL mode so reads can happen while writes are in progress.

**Limitations / production notes.** The limiter is in-memory and per-process. With several workers or servers, the same sliding-window logic would need to move to shared storage such as Redis (a sorted set per IP).

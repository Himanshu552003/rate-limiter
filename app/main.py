import secrets
import sqlite3
import string
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse

from app.database import get_db, init_db
from app.rate_limiter import enforce_create_limit
from app.schemas import LinkCreate, LinkOut, LinkStats

ALPHABET = string.ascii_letters + string.digits  # base62
CODE_LENGTH = 7  # 62^7 ≈ 3.5 trillion combinations
RECENT_VISITS_LIMIT = 10
IST = timezone(timedelta(hours=5, minutes=30), "IST")  # India Standard Time


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Link Shortener", version="1.0.0", lifespan=lifespan)


def now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def get_link(db: sqlite3.Connection, code: str) -> sqlite3.Row:
    row = db.execute("SELECT * FROM links WHERE short_code = ?", (code,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Short link '{code}' not found")
    return row


@app.post(
    "/api/links",
    response_model=LinkOut,
    status_code=201,
    dependencies=[Depends(enforce_create_limit)],
    responses={409: {"description": "Custom code already taken"},
               429: {"description": "Rate limit exceeded (see Retry-After header)"}},
)
def create_link(body: LinkCreate, request: Request, db: sqlite3.Connection = Depends(get_db)):
    url, created_at = str(body.url), now_iso()
    sql = "INSERT INTO links (short_code, original_url, created_at) VALUES (?, ?, ?)"

    if body.custom_code:
        code = body.custom_code
        try:
            with db:
                db.execute(sql, (code, url, created_at))
        except sqlite3.IntegrityError:  # UNIQUE constraint makes this race-safe
            raise HTTPException(status_code=409, detail=f"Custom code '{code}' is already taken")
    else:
        for _ in range(5):  # collisions are astronomically rare; retry just in case
            code = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
            try:
                with db:
                    db.execute(sql, (code, url, created_at))
                break
            except sqlite3.IntegrityError:
                continue
        else:
            raise HTTPException(status_code=500, detail="Could not generate a unique code")

    return LinkOut(
        short_code=code,
        short_url=f"{str(request.base_url).rstrip('/')}/{code}",
        original_url=url,
        created_at=created_at,
    )


@app.get("/api/links/{code}/stats", response_model=LinkStats,
         responses={404: {"description": "Short link not found"}})
def link_stats(code: str, db: sqlite3.Connection = Depends(get_db)):
    link = get_link(db, code)
    visits = db.execute(
        "SELECT visited_at FROM visits WHERE link_id = ? ORDER BY id DESC LIMIT ?",
        (link["id"], RECENT_VISITS_LIMIT),
    ).fetchall()
    return LinkStats(
        short_code=link["short_code"],
        original_url=link["original_url"],
        created_at=link["created_at"],
        total_clicks=link["click_count"],
        last_accessed_at=link["last_accessed_at"],
        recent_visits=[v["visited_at"] for v in visits],
    )


@app.get("/{code}", status_code=302, response_class=RedirectResponse,
         responses={404: {"description": "Short link not found"}})
def redirect(code: str, request: Request, db: sqlite3.Connection = Depends(get_db)):
    link = get_link(db, code)
    # Browsers prefetch URLs while the user types them; those aren't real visits.
    purpose = request.headers.get("sec-purpose", "") + request.headers.get("purpose", "")
    if "prefetch" in purpose.lower():
        return RedirectResponse(link["original_url"], status_code=302)
    ts = now_iso()
    with db:  # single transaction: counter + visit log stay consistent
        db.execute(
            "UPDATE links SET click_count = click_count + 1, last_accessed_at = ? WHERE id = ?",
            (ts, link["id"]),
        )
        db.execute("INSERT INTO visits (link_id, visited_at) VALUES (?, ?)", (link["id"], ts))
    # 302 (not 301) so browsers don't cache the redirect and skip tracking.
    return RedirectResponse(link["original_url"], status_code=302)

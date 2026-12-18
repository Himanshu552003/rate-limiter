import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app
from app.rate_limiter import SlidingWindowRateLimiter, limiter


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    limiter.reset()
    with TestClient(app) as c:
        yield c


def create(client, **body):
    return client.post("/api/links", json=body)


def test_create_auto_code(client):
    r = create(client, url="https://example.com/page")
    assert r.status_code == 201
    data = r.json()
    assert len(data["short_code"]) == 7
    assert data["short_url"].endswith("/" + data["short_code"])


def test_custom_code_and_duplicate(client):
    assert create(client, url="https://a.com", custom_code="promo").status_code == 201
    r = create(client, url="https://b.com", custom_code="promo")
    assert r.status_code == 409
    assert "already taken" in r.json()["detail"]


@pytest.mark.parametrize("url", ["not-a-url", "ftp://x.com", "javascript:alert(1)", ""])
def test_invalid_url(client, url):
    assert create(client, url=url).status_code == 422


@pytest.mark.parametrize("code", ["ab", "has space", "bad/slash", "api", "docs", "x" * 33])
def test_invalid_custom_code(client, code):
    assert create(client, url="https://a.com", custom_code=code).status_code == 422


def test_rate_limit_blocks_sixth_create_but_not_visits(client):
    for i in range(5):
        assert create(client, url="https://a.com", custom_code=f"code{i}").status_code == 201
    r = create(client, url="https://a.com")
    assert r.status_code == 429
    assert 1 <= int(r.headers["Retry-After"]) <= 60
    assert "retry in" in r.json()["detail"]
    # Visiting and stats are never rate-limited.
    for _ in range(10):
        assert client.get("/code0", follow_redirects=False).status_code == 302
    assert client.get("/api/links/code0/stats").status_code == 200


def test_redirect_and_tracking(client):
    create(client, url="https://example.com/x", custom_code="track")
    for _ in range(3):
        r = client.get("/track", follow_redirects=False)
        assert r.status_code == 302
        assert r.headers["location"] == "https://example.com/x"
    stats = client.get("/api/links/track/stats").json()
    assert stats["original_url"] == "https://example.com/x"
    assert stats["total_clicks"] == 3
    assert len(stats["recent_visits"]) == 3
    assert stats["last_accessed_at"] == stats["recent_visits"][0]


def test_browser_prefetch_not_counted(client):
    create(client, url="https://example.com", custom_code="pref")
    r = client.get("/pref", headers={"Sec-Purpose": "prefetch;prerender"}, follow_redirects=False)
    assert r.status_code == 302
    client.get("/pref", follow_redirects=False)
    assert client.get("/api/links/pref/stats").json()["total_clicks"] == 1


def test_unknown_code_404(client):
    assert client.get("/nope123", follow_redirects=False).status_code == 404
    assert client.get("/api/links/nope123/stats").status_code == 404


def test_limiter_window_expiry():
    t = [0.0]
    rl = SlidingWindowRateLimiter(limit=5, window=60, clock=lambda: t[0])
    for _ in range(5):
        assert rl.hit("ip") == 0
    t[0] = 20
    assert rl.hit("ip") == 40          # oldest hit expires at t=60
    assert rl.hit("other-ip") == 0     # limits are per client
    t[0] = 60
    assert rl.hit("ip") == 0           # window slid, allowed again

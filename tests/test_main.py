import pytest
from datetime import date, timedelta
from httpx import ASGITransport, AsyncClient
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import app
from db import init_db, get_entry, upsert_entry, get_streak, get_on_this_day


@pytest.fixture(autouse=True)
async def setup_db(tmp_path, monkeypatch):
    """Use a temp database for each test."""
    db_path = tmp_path / "test_dayline.db"
    monkeypatch.setattr("db.DB_PATH", str(db_path))
    await init_db()


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.mark.anyio
async def test_home_page_loads(client):
    resp = await client.get("/")
    assert resp.status_code == 200
    assert "dayline" in resp.text.lower()
    assert "auto-save" in resp.text


@pytest.mark.anyio
async def test_save_entry(client):
    today = date.today().isoformat()
    resp = await client.post("/save", data={"content": "Test entry", "date": today})
    assert resp.status_code == 200
    assert "saved" in resp.text.lower()

    # Verify it's in the DB
    entry = await get_entry(date.today())
    assert entry is not None
    assert entry["content"] == "Test entry"


@pytest.mark.anyio
async def test_streak_counting():
    today = date.today()
    yesterday = today - timedelta(days=1)

    # Add entries for today and yesterday
    await upsert_entry(today, "today")
    await upsert_entry(yesterday, "yesterday")

    streak = await get_streak()
    assert streak >= 2


@pytest.mark.anyio
async def test_search_entries(client):
    today = date.today().isoformat()
    await upsert_entry(date.today(), "finding nemo")
    resp = await client.get("/search?q=nemo")
    assert resp.status_code == 200
    assert "finding nemo" in resp.text


@pytest.mark.anyio
async def test_timeline(client):
    resp = await client.get("/timeline")
    assert resp.status_code == 200


@pytest.mark.anyio
async def test_on_this_day(client):
    resp = await client.get("/on-this-day")
    assert resp.status_code == 200


@pytest.mark.anyio
async def test_heatmap(client):
    resp = await client.get("/heatmap")
    assert resp.status_code == 200


@pytest.mark.anyio
async def test_delete_entry(client):
    today = date.today()
    await upsert_entry(today, "to be deleted")
    today_str = today.isoformat()
    resp = await client.delete(f"/entry/{today_str}")
    assert resp.status_code == 200

    entry = await get_entry(today)
    assert entry is None


@pytest.mark.anyio
async def test_upsert_overwrites(client):
    today = date.today()
    await upsert_entry(today, "first version")
    await upsert_entry(today, "updated version")

    entry = await get_entry(today)
    assert entry is not None
    assert entry["content"] == "updated version"


@pytest.mark.anyio
async def test_datetime_awareness():
    """Ensure date comparisons don't mix naive and aware datetimes."""
    today = date.today()
    await upsert_entry(today, "test")

    # get_on_this_day should work without datetime errors
    result = await get_on_this_day(today.month, today.day)
    assert isinstance(result, list)

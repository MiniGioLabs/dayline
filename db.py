import aiosqlite
from datetime import date, datetime, timezone

DB_PATH = "dayline.db"

async def get_db():
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    return db

async def init_db():
    db = await get_db()
    await db.execute("""
        CREATE TABLE IF NOT EXISTS entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date DATE UNIQUE NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMP NOT NULL DEFAULT (datetime('now'))
        )
    """)
    await db.execute("""
        CREATE INDEX IF NOT EXISTS idx_entries_date ON entries(entry_date)
    """)
    await db.commit()
    await db.close()

async def get_entry(entry_date: date):
    db = await get_db()
    row = await db.execute_fetchall(
        "SELECT * FROM entries WHERE entry_date = ?", (entry_date.isoformat(),)
    )
    await db.close()
    return row[0] if row else None

async def upsert_entry(entry_date: date, content: str):
    db = await get_db()
    await db.execute("""
        INSERT INTO entries (entry_date, content) VALUES (?, ?)
        ON CONFLICT(entry_date) DO UPDATE SET content = excluded.content
    """, (entry_date.isoformat(), content))
    await db.commit()
    await db.close()

async def get_all_entries(limit: int = 100, offset: int = 0):
    db = await get_db()
    rows = await db.execute_fetchall(
        "SELECT * FROM entries ORDER BY entry_date DESC LIMIT ? OFFSET ?",
        (limit, offset)
    )
    await db.close()
    return rows

async def get_on_this_day(month: int, day: int):
    """Get entries from this month/day across all years, excluding today."""
    db = await get_db()
    today = date.today().isoformat()
    rows = await db.execute_fetchall("""
        SELECT * FROM entries
        WHERE strftime('%m', entry_date) = ? AND strftime('%d', entry_date) = ?
        AND entry_date != ?
        ORDER BY entry_date DESC
    """, (f"{month:02d}", f"{day:02d}", today))
    await db.close()
    return rows

async def search_entries(query: str, limit: int = 50):
    db = await get_db()
    rows = await db.execute_fetchall(
        "SELECT * FROM entries WHERE content LIKE ? ORDER BY entry_date DESC LIMIT ?",
        (f"%{query}%", limit)
    )
    await db.close()
    return rows

async def get_streak():
    """Calculate current writing streak in days."""
    db = await get_db()
    rows = await db.execute_fetchall(
        "SELECT entry_date FROM entries ORDER BY entry_date DESC LIMIT 365"
    )
    await db.close()

    if not rows:
        return 0

    from datetime import timedelta
    today = date.today()
    dates = {date.fromisoformat(r["entry_date"]) for r in rows}

    # Check if today or yesterday has an entry (streak is current)
    if today not in dates and (today - timedelta(days=1)) not in dates:
        return 0

    streak = 0
    check_date = today if today in dates else today - timedelta(days=1)
    while check_date in dates:
        streak += 1
        check_date -= timedelta(days=1)

    return streak

async def get_all_entry_dates():
    """Return set of dates that have entries (for calendar heatmap)."""
    db = await get_db()
    rows = await db.execute_fetchall("SELECT entry_date FROM entries")
    await db.close()
    return {r["entry_date"] for r in rows}

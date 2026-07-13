from fastapi import FastAPI, Request, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from jinja2 import Environment, FileSystemLoader, select_autoescape
from datetime import date, timedelta, datetime
import calendar
import uvicorn

from db import (
    init_db, get_entry, upsert_entry, get_all_entries,
    get_on_this_day, search_entries, get_streak, get_all_entry_dates
)

app = FastAPI(title="dayline")

templates = Environment(
    loader=FileSystemLoader("templates"),
    autoescape=select_autoescape(["html", "xml"])
)


@app.on_event("startup")
async def startup():
    await init_db()


def template(name: str, **kwargs) -> HTMLResponse:
    return HTMLResponse(templates.get_template(name).render(**kwargs))


# ── Helpers for templates ────────────────────────────────────────────

def month_name(m: int) -> str:
    return calendar.month_name[m]


def format_date(d: str) -> str:
    dt = date.fromisoformat(d)
    return dt.strftime("%B %d, %Y")


def format_date_short(d: str) -> str:
    dt = date.fromisoformat(d)
    return dt.strftime("%b %d")


def day_of_week(d: str) -> str:
    dt = date.fromisoformat(d)
    return dt.strftime("%A")


def year_from_date(d: str) -> str:
    return d[:4]


def relative_date(d: str) -> str:
    dt = date.fromisoformat(d)
    today = date.today()
    diff = (today - dt).days
    if diff == 0:
        return "today"
    elif diff == 1:
        return "yesterday"
    elif diff < 7:
        return f"{diff} days ago"
    elif diff < 30:
        weeks = diff // 7
        return f"{weeks} week{'s' if weeks > 1 else ''} ago"
    elif diff < 365:
        months = diff // 30
        return f"{months} month{'s' if months > 1 else ''} ago"
    else:
        years = diff // 365
        return f"{years} year{'s' if years > 1 else ''} ago"


templates.globals.update({
    "month_name": month_name,
    "format_date": format_date,
    "format_date_short": format_date_short,
    "day_of_week": day_of_week,
    "year_from_date": year_from_date,
    "relative_date": relative_date,
    "today": date.today(),
    "now": datetime.now,
})


# ── Routes ────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    today = date.today()
    entry = await get_entry(today)
    on_this_day = await get_on_this_day(today.month, today.day)
    streak = await get_streak()
    recent = await get_all_entries(limit=30)

    return template("index.html",
        entry=entry,
        on_this_day=on_this_day,
        streak=streak,
        recent=recent,
        today=today,
        active_tab="today"
    )


@app.get("/timeline", response_class=HTMLResponse)
async def timeline(offset: int = Query(0)):
    entries = await get_all_entries(limit=30, offset=offset)
    more = len(entries) == 30
    return template("_timeline.html", entries=entries, offset=offset, more=more)


@app.get("/on-this-day", response_class=HTMLResponse)
async def on_this_day_page():
    today = date.today()
    entries = await get_on_this_day(today.month, today.day)
    return template("_onthisday.html", entries=entries, today=today)


@app.get("/search", response_class=HTMLResponse)
async def search_page(q: str = Query("")):
    if not q.strip():
        return template("_search.html", results=[], query="")
    results = await search_entries(q.strip())
    return template("_search.html", results=results, query=q.strip())


@app.get("/heatmap", response_class=HTMLResponse)
async def heatmap_page():
    today = date.today()
    # Get last 365 days for heatmap
    dates_with_entries = await get_all_entry_dates()
    year_ago = today - timedelta(days=364)

    weeks_data = []
    # Build weeks (Sunday-Saturday), starting from a year ago
    current = year_ago
    # Align to Sunday
    while current.weekday() != 6:
        current -= timedelta(days=1)

    week = []
    day_cursor = current
    while day_cursor <= today:
        d_str = day_cursor.isoformat()
        week.append({
            "date": d_str,
            "has_entry": d_str in dates_with_entries,
            "is_today": day_cursor == today,
            "is_future": day_cursor > today,
        })
        if day_cursor.weekday() == 6:  # Saturday
            weeks_data.append(week)
            week = []
        day_cursor += timedelta(days=1)
    if week:
        weeks_data.append(week)

    return template("_heatmap.html", weeks=weeks_data, today=today)


# ── POST: auto-save entry ────────────────────────────────────────────

@app.post("/save", response_class=HTMLResponse)
async def save_entry(request: Request):
    form = await request.form()
    content = form.get("content", "").strip()
    entry_date_str = form.get("date", date.today().isoformat())
    entry_date = date.fromisoformat(entry_date_str)

    await upsert_entry(entry_date, content)

    streak = await get_streak()
    entry = await get_entry(entry_date)

    return template("_entry_saved.html", entry=entry, streak=streak, today=date.today())


# ── DELETE entry ─────────────────────────────────────────────────────

@app.delete("/entry/{entry_date}", response_class=HTMLResponse)
async def delete_entry(entry_date: str):
    from db import get_db
    db = await get_db()
    await db.execute("DELETE FROM entries WHERE entry_date = ?", (entry_date,))
    await db.commit()
    await db.close()

    today = date.today()
    entry = await get_entry(today)
    streak = await get_streak()
    recent = await get_all_entries(limit=30)

    return template("_delete_refresh.html", entry=entry, streak=streak, recent=recent, today=today)


# ── Static files ─────────────────────────────────────────────────────

@app.get("/static/{path:path}")
async def static_files(path: str):
    from fastapi.responses import FileResponse
    return FileResponse(f"static/{path}")


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8080, reload=True)

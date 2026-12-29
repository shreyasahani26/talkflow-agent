"""SQLite storage."""
import json
import os
import random
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path


def _path() -> str:
    return os.getenv("DATABASE_PATH", str(Path(__file__).resolve().parent.parent / "voxdesk.db"))


def _run(sql: str, args: tuple = ()) -> list[sqlite3.Row]:
    with closing(sqlite3.connect(_path())) as con:
        con.row_factory = sqlite3.Row
        with con:
            return con.execute(sql, args).fetchall()


def init() -> None:
    _run("CREATE TABLE IF NOT EXISTS calls(id TEXT PRIMARY KEY, channel TEXT, demo INTEGER, created REAL, state TEXT)")
    _run("CREATE TABLE IF NOT EXISTS dnc(number TEXT PRIMARY KEY)")
    if os.getenv("DEMO_DATA", "0") != "1":
        _run("DELETE FROM calls WHERE demo=1")  # remove sample calls left from an earlier run
    elif not _run("SELECT 1 FROM calls LIMIT 1"):
        _seed()


def save(call_id: str, state: dict, channel: str = "browser", demo: bool = False) -> None:
    _run("INSERT INTO calls VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state",
         (call_id, channel, int(demo), state["started"], json.dumps(state)))


def get(call_id: str) -> dict | None:
    rows = _run("SELECT * FROM calls WHERE id=?", (call_id,))
    return _row(rows[0]) if rows else None


def recent(include_phone: bool, limit: int = 200) -> list[dict]:
    where = "" if include_phone else "WHERE channel = 'browser'"  # calls with other people are private
    return [_row(r) for r in _run(f"SELECT * FROM calls {where} ORDER BY created DESC LIMIT ?", (limit,))]


def _row(r: sqlite3.Row) -> dict:
    return {"id": r["id"], "channel": r["channel"], "demo": bool(r["demo"]), **json.loads(r["state"])}


def phone_calls_today() -> int:
    return _run("SELECT COUNT(*) FROM calls WHERE channel='phone' AND created > ?", (time.time() - 86400,))[0][0]


def add_dnc(number: str) -> None:
    _run("INSERT OR IGNORE INTO dnc VALUES(?)", (number,))


def is_dnc(number: str) -> bool:
    return bool(_run("SELECT 1 FROM dnc WHERE number=?", (number,)))


def _seed() -> None:
    """Clearly-labelled sample calls so the charts aren't empty on first run."""
    from .agent import SCRIPTS, new_state, respond
    paths = [["yes", "we use excel sheets", "sounds useful", "yes please"],
             ["sure", "how much does it cost", "we have a team of five", "okay", "yes"],
             ["i am busy call me later"], ["yes", "not interested", "no thank you"],
             ["who is this", "okay", "we already use another tool", "yes", "yes"],
             ["stop calling me"]]
    rng = random.Random(7)
    for _ in range(48):
        state = new_state(rng.choice(list(SCRIPTS)))
        for line in rng.choices(paths, weights=[5, 4, 2, 2, 3, 1])[0]:
            if state["ended"]:
                break
            respond(state, line)
        state["started"] = time.time() - rng.uniform(0, 7 * 86400)
        save(uuid.UUID(int=rng.getrandbits(128)).hex, state, demo=True)

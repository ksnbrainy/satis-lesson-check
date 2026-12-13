"""What the agent itself cost, by class of call: a runs file made from the agent's own record.

    python -m satis_counter.cost --dir ~/agent-counter [--state-db ~/.hermes/state.db] [--log FILE ...]

It reads only: the agent's database (opened read-only) and its `agent.log*` files. It calls no
model. It writes two files into `<dir>/cost/`: `runs.jsonl`, one line per run with counts and
labels (class, model, calls, token counts, the day; for a scheduled job its name), and
`coverage.json` (the days the log covers and what could not be read). No message, prompt or
reply is written: the only text read is a scheduled run's last reply, tested in memory for the
agent's "nothing to report" marker. The weekly receipt (`python -m satis_counter.receipt`) reads
these files; give it `--prices FILE` for money, else it shows tokens.

How a run is classed, from the session's `source`: `cron` is "scheduled", `kanban` and
`subagent` are "sub-agent", `oneshot` is "oneshot", every other source is "interactive"
(a person's chats on any channel; `coverage.json` lists the sources counted so). The agent's own
side calls (background reviews, cache refreshes, titles, summaries) are "auxiliary: <task>".

What a line is: a session's model calls on one model on one day, from the log's `API call`
lines (a chat that runs for days is one line a day; a scheduled run is kept whole on the day of
its first call). A scheduled run that called the model and ended with the marker has outcome
"nothing". A background review is one line per logged review, "nothing" when it saved nothing.
Other auxiliary rows come from the database, which holds no time for them: they take the day
their session started. The agent's own session total holds the plain calls and the cache
refreshes; every other auxiliary line is marked as not in it.

The log is the only place a call's time and model are written, and logs rotate: the file covers
the days the log still holds. Run it nightly to keep more (it keeps the lines of days the log
no longer covers).
"""

from __future__ import annotations

import sys

if __name__ == "__main__" and sys.version_info < (3, 12):
    # Any Python 3 reads this far, so an old `python3` gets one line and no traceback
    # (everything below needs 3.12 or later).
    sys.stderr.write(
        "satis_counter.cost: not run: Python %d.%d; this command needs 3.12 or later "  # noqa: UP031
        "(give its full path)\n" % sys.version_info[:2]
    )
    sys.exit(2)

import argparse
import collections
import json
import os
import re
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

CLASS_BY_SOURCE = {
    "cron": "scheduled",
    "kanban": "sub-agent",
    "subagent": "sub-agent",
    "oneshot": "oneshot",
}
CHATS = "interactive"
SILENT = {"[SILENT]", "SILENT", "NO_REPLY", "NO REPLY"}
#: The harness's session total holds the task-less rows and these tasks' rows.
IN_TOTAL = ("cache_warm",)

CALL = re.compile(
    r"^(\d{4}-\d\d-\d\d) \d\d:\d\d:\d\d,\d+ INFO \[([^\]]*)\] agent\.conversation_loop: API call #(\d+): "
    r"model=(\S+) provider=\S+ in=(\d+) out=(\d+) total=\d+ latency=[\d.]+s"
    r"(?: cache=(\d+)/\d+ \(\d+%\))?(?: write=(\d+))?"
)
REVIEW_DONE = re.compile(
    r"^(\S+ \S+) INFO (?:\[([^\]]*)\] )?agent\.background_review: Background review complete: "
    r"thread=\S+ calls=(\d+) in=(\d+) out=(\d+) cache_read=(\d+) result=(\S+)"
)
REVIEW_TURN = re.compile(
    r"^(\S+ \S+) INFO \[[^\]]*\] agent\.turn_context: conversation turn: session=(\S+) model=(\S+) "
)
REVIEW_PROMPT = "msg='Review the conversation above"


class CostError(ValueError):
    """The record cannot be read as expected; the message says what is missing, never a path's content."""


def parse_log(logs: list[Path]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], int]:
    """The model calls, the finished background reviews with a session (each with the model of the
    review turn it follows), and the number of reviews logged without a session."""
    calls, seen, turns, done = [], set(), [], []
    for path in logs:
        with open(path, errors="replace") as lines:
            for line in lines:
                if "API call #" in line:
                    m = CALL.match(line)
                    if not m:
                        continue
                    day, sid, n, model, inp, out, cr, w = m.groups()
                    key = (line[:23], sid, n, inp, out)
                    if key in seen:  # rotated logs can overlap
                        continue
                    seen.add(key)
                    calls.append(
                        {"day": day, "sid": sid, "model": model, "prompt": int(inp)}
                        | {"out": int(out), "cr": int(cr or 0), "w": int(w or 0)}
                    )
                elif REVIEW_PROMPT in line:
                    m = REVIEW_TURN.match(line)
                    if m:
                        turns.append({"ts": m[1], "sid": m[2], "model": m[3]})
                elif "Background review complete" in line:
                    m = REVIEW_DONE.match(line)
                    if m and (m[1], m[2]) not in seen:
                        seen.add((m[1], m[2]))
                        done.append(
                            {"ts": m[1], "sid": m[2], "calls": int(m[3]), "input": int(m[4])}
                            | {"output": int(m[5]), "cache_read": int(m[6]), "result": m[7]}
                        )
    turns.sort(key=lambda t: t["ts"])
    used: set[int] = set()
    for review in sorted(done, key=lambda d: d["ts"]):
        open_turns = [
            i
            for i, t in enumerate(turns)
            if i not in used and t["ts"] <= review["ts"] and t["sid"] == review["sid"]
        ]
        review["model"] = turns[open_turns[-1]]["model"] if open_turns else None
        used.update(open_turns[-1:])
    return calls, [r for r in done if r["sid"]], sum(1 for r in done if not r["sid"])


def silent(text: str | None) -> bool:
    if text is None:
        return True
    lines = [line.strip().upper() for line in text.strip().splitlines() if line.strip()]
    return text.strip().upper() in SILENT or bool(lines and (lines[0] in SILENT or lines[-1] in SILENT))


def share(total: int, weights: list[int]) -> list[int]:
    """`total` split by `weights` in whole numbers that sum to `total` (largest remainder)."""
    whole = sum(weights)
    if not whole:
        return [total] + [0] * (len(weights) - 1) if weights else []
    exact = [total * w / whole for w in weights]
    parts = [int(x) for x in exact]
    for i in sorted(range(len(weights)), key=lambda i: -(exact[i] - parts[i]))[: total - sum(parts)]:
        parts[i] += 1
    return parts


def _day(started: Any) -> str | None:
    """The local day of a session's `started_at` (seconds, or text a date can be read from)."""
    if isinstance(started, (int, float)) and not isinstance(started, bool):
        try:
            return datetime.fromtimestamp(started).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(started, str) and re.match(r"\d{4}-\d\d-\d\d", started):
        return started[:10]
    return None


def _columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def _usage(inp: int, cw: int, cr: int, out: int) -> dict[str, int]:
    return {"input": inp, "cache_write": cw, "cache_read": cr, "output": out}


def make_runs(db_path: Path, logs: list[Path]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The runs and what they cover. Raises `CostError` when the record is not the shape it reads."""
    if not Path(db_path).is_file():
        raise CostError("no agent database at --state-db")
    logs = [Path(p) for p in logs if Path(p).is_file()]
    if not logs:
        raise CostError("no agent log file found (give --log FILE ...)")
    calls, reviews, reviews_without_session = parse_log(logs)
    if not calls:
        raise CostError(
            "the log holds no `API call` line this reads (the agent's version writes its log another way)"
        )
    db = sqlite3.connect(f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True)
    try:
        have = _columns(db, "sessions")
        if not {"id", "source"} <= have:
            raise CostError("the database has no `sessions` table with `id` and `source`")
        wanted = [c if c in have else f"NULL AS {c}" for c in ("title", "model", "started_at")]
        sessions = {
            r[0]: {"source": r[1], "title": r[2], "model": r[3], "day": _day(r[4])}
            for r in db.execute(f"SELECT id, source, {', '.join(wanted)} FROM sessions")  # noqa: S608
        }
        last_reply: dict[str, str] = {}
        if {"session_id", "role", "content"} <= _columns(db, "messages"):
            for sid, content in db.execute(
                "SELECT m.session_id, m.content FROM messages m JOIN sessions s ON s.id = m.session_id "
                "WHERE m.role = 'assistant' AND s.source = 'cron' ORDER BY m.session_id, m.id"
            ):
                if isinstance(content, str) and content.strip():
                    last_reply[sid] = content
        usage_columns = _columns(db, "session_model_usage")
        aux_rows = []
        if {
            "session_id",
            "task",
            "model",
            "api_call_count",
            "input_tokens",
            "output_tokens",
        } <= usage_columns:
            reads = [
                c if c in usage_columns else f"0 AS {c}" for c in ("cache_read_tokens", "cache_write_tokens")
            ]
            aux_rows = db.execute(
                "SELECT session_id, task, model, api_call_count, input_tokens, output_tokens, "  # noqa: S608
                f"{', '.join(reads)} FROM session_model_usage WHERE coalesce(task, '') != ''"
            ).fetchall()
    except sqlite3.Error as error:
        raise CostError(f"the database cannot be read ({type(error).__name__})") from None
    finally:
        db.close()

    def kind_of(sid: str) -> str:
        return CLASS_BY_SOURCE.get(sessions[sid]["source"], CHATS)

    # Sessions: the log's calls by session, model and day; a scheduled run whole on its first day.
    by_key: dict[tuple[str, str, str], list[int]] = collections.defaultdict(lambda: [0] * 6)
    first_day: dict[str, str] = {}
    unknown = set()
    for c in calls:
        sid = c["sid"]
        if sid not in sessions:
            unknown.add(sid)
            continue
        first_day.setdefault(sid, c["day"])
        day = first_day[sid] if kind_of(sid) in ("scheduled", "oneshot") else c["day"]
        a = by_key[(sid, c["model"], day)]
        a[0] += 1
        a[1] += max(c["prompt"] - c["cr"] - c["w"], 0)
        a[2] += c["w"]
        a[3] += c["cr"]
        a[4] += c["out"]
        a[5] = max(a[5], c["prompt"])
    days = sorted({c["day"] for c in calls})
    rows: list[dict[str, Any]] = []
    for (sid, model, day), (n, inp, cw, cr, out, largest) in sorted(by_key.items()):
        kind = kind_of(sid)
        row = {"class": kind, "model": model, "day": day, "calls": n, "usage": _usage(inp, cw, cr, out)}
        row |= {"largest_prompt": largest, "in_harness_total": True}
        if kind == "scheduled":
            row["job"] = (sessions[sid]["title"] or "").split(" · ")[0].strip() or "(no name)"
            row["outcome"] = "nothing" if silent(last_reply.get(sid)) else "work"
        rows.append(row)
    called = {sid for sid, _model, _day in by_key}
    for sid, s in sessions.items():
        # A session that called no model, inside the days the log covers: a run, at no cost.
        if sid not in called and s["day"] and days[0] <= s["day"] <= days[-1]:
            row = {"class": kind_of(sid), "model": s["model"], "day": s["day"], "calls": 0}
            row |= {"usage": _usage(0, 0, 0, 0), "in_harness_total": True}
            if row["class"] == "scheduled":
                row["job"] = (s["title"] or "").split(" · ")[0].strip() or "(no name)"
            rows.append(row)

    # Auxiliary calls. Background reviews one line per logged review; the rest one per database row.
    aux: dict[tuple[str, str, str], list[int]] = collections.defaultdict(lambda: [0] * 5)
    for sid, task, model, n, inp, out, cr, cw in aux_rows:
        a = aux[(sid, task, model or "")]
        for i, value in enumerate((n, inp, out, cr, cw)):
            a[i] += value or 0
    by_row: dict[tuple[str, str, str], list[dict[str, Any]]] = collections.defaultdict(list)
    for r in reviews:
        model = r["model"]
        if model is None or (r["sid"], "background_review", model) not in aux:
            rows_of = [k for k in aux if k[0] == r["sid"] and k[1] == "background_review"]
            model = rows_of[0][2] if len(rows_of) == 1 else model
        by_row[(r["sid"], "background_review", model or "")].append(r)
    mismatched = 0
    for key, (n, inp, out, cr, cw) in sorted(aux.items()):
        sid, task, model = key
        kind = f"auxiliary: {task}"
        counted = task in IN_TOTAL
        logged = by_row.pop(key, None) if task == "background_review" else None
        if logged:
            sums = [sum(r[f] for r in logged) for f in ("calls", "input", "output", "cache_read")]
            mismatched += [n, inp, out, cr] != sums
            # When the log no longer holds all of a row's reviews, only their part of its writes.
            if sums[0] < n:
                cw = round(cw * sums[0] / n)
            for r, w in zip(logged, share(cw, [r["calls"] for r in logged]), strict=True):
                rows.append(
                    {"class": kind, "model": model or None, "day": r["ts"][:10], "calls": r["calls"]}
                    | {"usage": _usage(r["input"], w, r["cache_read"], r["output"])}
                    | {"outcome": "nothing" if r["result"] == "none" else "work", "in_harness_total": counted}
                )
            continue
        day = sessions.get(sid, {}).get("day")
        if day is None or not days[0] <= day <= days[-1]:
            continue  # no time for it inside the days the log covers
        rows.append(
            {"class": kind, "model": model or None, "day": day, "calls": n}
            | {"usage": _usage(inp, cw, cr, out), "in_harness_total": counted}
        )
    # A logged review with no database row (an older agent version keeps no such rows).
    for (_sid, _task, model), logged in sorted(by_row.items()):
        for r in logged:
            rows.append(
                {"class": "auxiliary: background_review", "model": model or None, "day": r["ts"][:10]}
                | {"calls": r["calls"], "usage": _usage(r["input"], 0, r["cache_read"], r["output"])}
                | {"outcome": "nothing" if r["result"] == "none" else "work", "in_harness_total": False}
            )
    chats = sorted({s["source"] for s in sessions.values() if s["source"] not in CLASS_BY_SOURCE} - {None})
    coverage = {
        "method": "hermes-runs-v1",
        "from": days[0],
        "to": days[-1],
        "calls": len(calls),
        "sessions_with_calls": len(called),
        "sources_counted_as_chats": chats,
        "calls_of_sessions_not_in_database": sum(1 for c in calls if c["sid"] in unknown),
        "reviews_logged": len(reviews),
        "reviews_logged_without_session": reviews_without_session,
        "review_rows_whose_logged_sums_differ": mismatched,
        "auxiliary_rows_in_database": len(aux),
    }
    return rows, coverage


def merge(
    old: list[dict[str, Any]], new: list[dict[str, Any]], coverage: dict[str, Any]
) -> list[dict[str, Any]]:
    """Lines of days before what the log now covers are kept; every later day is written afresh."""
    kept = [row for row in old if isinstance(row.get("day"), str) and row["day"] < coverage["from"]]
    if kept:
        coverage["from"] = min(row["day"] for row in kept)
        coverage["kept_from_earlier_runs"] = len(kept)
    return kept + new


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="satis_counter.cost", description=__doc__.split("\n\n")[0])
    p.add_argument("--dir", required=True, help="the counter's private folder; `cost/` is written inside it")
    p.add_argument("--state-db", default="~/.hermes/state.db", help="the agent's database, read only")
    p.add_argument("--log", nargs="+", help="the agent's log files (default: agent.log* beside the database)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    db = Path(args.state_db).expanduser()
    logs = (
        [Path(p).expanduser() for p in args.log]
        if args.log
        else sorted((db.parent / "logs").glob("agent.log*"))
    )
    out = Path(args.dir).expanduser() / "cost"
    try:
        rows, coverage = make_runs(db, logs)
    except CostError as error:
        print(f"satis_counter.cost: {error}", file=sys.stderr)
        return 2
    os.makedirs(out, mode=0o700, exist_ok=True)
    old = []
    if (out / "runs.jsonl").is_file():
        for line in (out / "runs.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                old.append(row)
    rows = merge(old, rows, coverage)
    coverage["made"] = time.strftime("%Y-%m-%d %H:%M")
    for name, text in (
        ("runs.jsonl", "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows)),
        ("coverage.json", json.dumps(coverage, indent=2, sort_keys=True) + "\n"),
    ):
        tmp = out / (name + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, out / name)
    print(
        f"{len(rows):,} lines for {coverage['from']} to {coverage['to']}: {coverage['calls']:,} model calls "
        f"in {coverage['sessions_with_calls']:,} sessions, {coverage['reviews_logged']:,} background reviews."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""The person's yes or no to each lesson a counter proposed.

    python -m satis_lessons review FILE [--dir COUNTER_FOLDER] [--group agent]
    python -m satis_lessons review FILE --list
    python -m satis_lessons review FILE --keep 3 5 --drop 4

A counter's lesson is a model's reading of the chats, and a chat can hold text nobody meant as a
correction: a pasted page, a tool's output, a file's content. So it enters the lesson file as
`proposed`, and no agent is given it until the person keeps it here (or sets `"state": "kept"` by
hand). Keep makes it `kept`; drop makes it `retired`, so it is not proposed again. With `--dir`,
each lesson is shown with the person's own message it was read from, when the counter's folder
still holds it.

Nothing here calls a model or uses the network. The lesson's text is printed on the terminal of
the person whose file it is, and nowhere else.
"""

from __future__ import annotations

import shlex
import sys
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from . import store as s

WORDS_MAX = 400


def printable(text: str) -> str:
    """One line for a terminal: a model wrote the lesson from text anyone could have put in a
    chat, so nothing but printable characters reaches the screen (no escape sequence)."""
    return "".join(ch if ch.isprintable() else " " for ch in " ".join(text.split()))


def command() -> str:
    """`python -m satis_lessons` as it works from any folder on this machine: this Python by its
    full path (stock macOS has no `python`), and the folder that holds the package on the path."""
    folder = Path(__file__).resolve().parent.parent
    return (
        f"PYTHONPATH={shlex.quote(str(folder))} {shlex.quote(sys.executable or 'python3')} -m satis_lessons"
    )


def times_said(lesson: Mapping[str, Any]) -> int:
    """How often the person said it, by the counter's reading: the first time and every repeat."""
    return 1 + sum(e.get("n", 1) for e in lesson.get("said_again", []) if isinstance(e, dict))


def waiting(store: s.Store) -> list[dict[str, Any]]:
    """The proposed lessons, the most often said first, then the most recently said."""
    rows = [lesson for lesson in store.lessons if s.proposed(lesson)]
    rows.sort(key=lambda lesson: (times_said(lesson), s.last_said(lesson), lesson["id"]), reverse=True)
    return rows


def said_words(folder: str | Path | None, group: str, lessons: Iterable[Mapping[str, Any]]) -> dict[int, str]:
    """Lesson id -> the person's message the counter read it from, where the folder still has it."""
    if not folder:
        return {}
    root = Path(folder).expanduser()
    wanted = {
        lesson["from_key"]: lesson["id"] for lesson in lessons if isinstance(lesson.get("from_key"), str)
    }
    found: dict[int, str] = {}
    events: dict[str, dict[int, str]] = {}
    for row in s.read_rows(root / "review" / f"{group}.review.lessons.jsonl"):
        key = s.counter_key(row, group)
        session, at = row.get("session"), row.get("at")
        if key not in wanted or not isinstance(session, str) or not s._SESSION.match(session):
            continue
        if session not in events:
            events[session] = {
                e["i"]: e["text"]
                for e in s.read_rows(root / "import" / f"{session}.events.jsonl")
                if s._is_int(e.get("i")) and e.get("role") == "user" and isinstance(e.get("text"), str)
            }
        words = printable(events[session].get(at, ""))
        if words:
            found[wanted[key]] = words if len(words) <= WORDS_MAX else words[:WORDS_MAX] + " ..."
    return found


def shown(lesson: Mapping[str, Any], words: str | None = None) -> list[str]:
    """One proposed lesson as the person sees it."""
    n = times_said(lesson)
    about = printable(", ".join(str(name) for name in lesson.get("tool") or []))
    where = " ".join(
        part
        for part in (
            f"read from your chats with `{printable(str(lesson['from']))}`" if lesson.get("from") else "",
            f"on {printable(str(lesson['learned']))}" if lesson.get("learned") else "",
        )
        if part
    )
    lines = [
        f"Lesson {lesson['id']}: by the counter's reading you said this {n} time{'' if n == 1 else 's'}"
        + (f" ({where})" if where else ""),
        f"  the lesson, as a model wrote it: {printable(lesson['text'])}",
    ]
    if about:
        lines.append(f"  about the tool: {about}")
    lines.append(
        f"  your message it was read from: {words}"
        if words
        else "  (your own message is not shown: give the counter's folder with --dir to see it)"
    )
    return lines


def decide(path: str | Path, keep: Iterable[int] = (), drop: Iterable[int] = ()) -> dict[str, int]:
    """Keep and drop proposed lessons by number; the file is written once. Counts only.

    Only a proposed lesson can be decided here: a number that is not waiting is an error and
    nothing is written. A file from before lessons were proposed first is set back as it is read.
    """
    path = Path(path).expanduser()
    store = s.read(path)
    set_back = s.set_back(store)
    keep, drop = set(keep), set(drop)
    if keep & drop:
        raise s.LessonsError("a lesson cannot be both kept and dropped")
    by_id = {lesson["id"]: lesson for lesson in store.lessons}
    for number in sorted(keep | drop):
        if number not in by_id or not s.proposed(by_id[number]):
            raise s.LessonsError(f"lesson {number} is not waiting for a decision; nothing written")
    for number in keep:
        by_id[number]["state"] = "kept"
    for number in drop:
        by_id[number]["state"] = "retired"
    if keep or drop or set_back:
        s.write(path, store)
    return {"kept": len(keep), "dropped": len(drop), "set_back": set_back, "waiting": len(waiting(store))}


def run(
    path: str | Path,
    folder: str | Path | None = None,
    group: str = "agent",
    ask: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
) -> dict[str, int]:
    """Ask about each proposed lesson in turn; write once at the end (also after `q`)."""
    store = s.read(Path(path).expanduser())
    s.set_back(store)  # shown as waiting; `decide` below sets the file itself back
    rows = waiting(store)
    if not rows:
        out("No lesson is waiting for your decision.")
        return decide(path)
    words = said_words(folder, group, rows)
    out(
        f"{len(rows)} lesson{'' if len(rows) == 1 else 's'} proposed by the counter. No agent is "
        "given a lesson until you keep it."
    )
    keep: list[int] = []
    drop: list[int] = []
    for lesson in rows:
        out("")
        for line in shown(lesson, words.get(lesson["id"])):
            out(line)
        while True:
            try:
                answer = ask("  keep, drop, skip or quit? [k/d/s/q] ").strip().lower()
            except EOFError:
                answer = "q"
            if answer in ("k", "keep", "d", "drop", "s", "skip", "", "q", "quit"):
                break
        if answer in ("q", "quit"):
            break
        if answer in ("k", "keep"):
            keep.append(lesson["id"])
        elif answer in ("d", "drop"):
            drop.append(lesson["id"])
    return decide(path, keep, drop)


def summary(done: Mapping[str, int]) -> str:
    said = f"{done['kept']} kept, {done['dropped']} dropped, {done['waiting']} still waiting"
    if done.get("set_back"):
        said += (
            f"; {done['set_back']} lessons an earlier version had kept without asking you "
            "were set back to proposed"
        )
    return said


def terminal(stream: Any = None) -> bool:
    stream = sys.stdin if stream is None else stream
    try:
        return bool(stream.isatty())
    except (AttributeError, ValueError):
        return False

"""The person's yes or no to each lesson a counter proposed.

    python -m satis_lessons review FILE [--dir COUNTER_FOLDER] [--group agent]
    python -m satis_lessons review FILE --list
    python -m satis_lessons review FILE --keep 3 5 --drop 4
    python -m satis_lessons review FILE --one-by-one

A counter's lesson is a model's reading of the chats, and a chat can hold text nobody meant as a
correction: a pasted page, a tool's output, a file's content. So it enters the lesson file as
`proposed`, and no agent is given it until the person keeps it here (or sets `"state": "kept"` by
hand). Keep makes it `kept`; drop makes it `retired`, so it is not proposed again. With `--dir`,
each lesson is shown with the person's own message it was read from, when the counter's folder
still holds it.

With more than a few lessons waiting, they are shown in piles and one answer decides a pile (`k`,
`d`, `k except 3 7`, or `o` to go one by one). The piles are sorted by rule, never by a model:
said more than once; said once; said once and long ago. A lesson whose text holds a command, an
address or a path is in none of these: it is asked about by itself, always, because a pasted page
in a chat is where such a lesson would come from and a yes to a pile must not carry it in.
Every lesson of a pile is printed in full before the one answer.

Nothing here calls a model or uses the network. The lesson's text is printed on the terminal of
the person whose file it is, and nowhere else.
"""

from __future__ import annotations

import re
import shlex
import sys
from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import store as s

WORDS_MAX = 400
PILES_FROM = 6  # this many waiting or more: shown in piles
OLD_DAYS = 14  # said once and not since this many days: the "long ago" pile

# Text that could be run, fetched or opened: an address, a path, a shell's punctuation, or a word
# that starts a command. Broad on purpose: a lesson it catches is only asked about by itself.
_RUNNABLE = re.compile(
    r"""://|\bwww\.|\b[\w.-]+@[\w-]+\.\w|          # an address
        \b[\w-]+\.(?:com|net|org|io|sh|dev|ai|app|xyz|ru|cn|co)\b|
        (?:^|[\s"'(=])(?:~|\.{1,2})?/[\w.~-]|\\|[\w.-]+/[\w.-]+\.[A-Za-z]\w*|  # a path
        [`|$]|&&|\s--?[A-Za-z][\w-]*=?|            # a shell's punctuation, a flag
        \b(?:curl|wget|sudo|bash|zsh|sh|eval|exec|chmod|chown|rm|ssh|scp|nc|pip3?|npm|npx|
            brew|docker|python3?|node|base64|powershell|osascript)\b
    """,
    re.VERBOSE | re.IGNORECASE,
)
PILES = (
    ("again", "said more than once"),
    ("once", "said once"),
    ("old", f"said once, and not since {OLD_DAYS} days or more"),
    ("alone", "holds a command, an address or a path: asked one by one, always"),
)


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


def days_said(lesson: Mapping[str, Any]) -> int:
    """On how many different days the file says it was said."""
    days = {e.get("on") for e in lesson.get("said_again", []) if isinstance(e, dict)}
    days.add(lesson.get("learned"))
    return len(days - {None, ""})


def runnable(lesson: Mapping[str, Any]) -> bool:
    """Whether the lesson's text holds something that could be run, fetched or opened."""
    return bool(_RUNNABLE.search(str(lesson.get("text", ""))))


def pile_of(lesson: Mapping[str, Any], today: date) -> str:
    """The pile a proposed lesson is in, by rule alone (see the module's text)."""
    if runnable(lesson):
        return "alone"
    if times_said(lesson) > 1:
        return "again"
    last = s.last_said(lesson)
    try:
        old = bool(last) and date.fromisoformat(last[:10]) <= today - timedelta(days=OLD_DAYS)
    except ValueError:
        old = False
    return "old" if old else "once"


def piles(rows: Iterable[dict[str, Any]], today: date | None = None) -> dict[str, list[dict[str, Any]]]:
    """The waiting lessons by pile, each pile in the order `waiting` gave."""
    today = today or date.today()
    sorted_: dict[str, list[dict[str, Any]]] = {name: [] for name, _ in PILES}
    for lesson in rows:
        sorted_[pile_of(lesson, today)].append(lesson)
    return sorted_


def pile_answer(answer: str, ids: Iterable[int]) -> tuple[str, set[int]] | None:
    """One answer for a pile -> (what, the numbers left out of it); None when it cannot be read.

    `k` and `d` take the whole pile; `k except 3 7` leaves 3 and 7 waiting. A number that is not
    in the pile makes the answer unreadable: nothing is guessed.
    """
    words = answer.replace(",", " ").lower().split()
    short = {"keep": "k", "drop": "d", "one": "o", "skip": "s", "quit": "q"}
    what = short.get(words[0], words[0]) if words else "s"
    if what not in ("k", "d", "o", "s", "q"):
        return None
    rest = words[1:]
    if not rest:
        return what, set()
    if what not in ("k", "d") or rest[0] not in ("except", "but", "not") or len(rest) < 2:
        return None
    if not all(word.isdigit() for word in rest[1:]):
        return None
    out = {int(word) for word in rest[1:]}
    return (what, out) if out <= set(ids) else None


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


def _ask_one(
    lesson: Mapping[str, Any], words: str | None, ask: Callable[[str], str], out: Callable[[str], None]
) -> str:
    """Show one lesson and ask; returns k, d, s or q."""
    out("")
    for line in shown(lesson, words):
        out(line)
    while True:
        try:
            answer = ask("  keep, drop, skip or quit? [k/d/s/q] ").strip().lower()
        except EOFError:
            return "q"
        if answer in ("k", "keep", "d", "drop", "s", "skip", "", "q", "quit"):
            return (answer or "s")[0]


def run(
    path: str | Path,
    folder: str | Path | None = None,
    group: str = "agent",
    ask: Callable[[str], str] = input,
    out: Callable[[str], None] = print,
    one_by_one: bool = False,
    today: date | None = None,
) -> dict[str, int]:
    """Ask about the proposed lessons; write once at the end (also after `q`).

    Fewer than `PILES_FROM` waiting, or `one_by_one`: each in turn. Otherwise in piles, one
    answer a pile; the pile of lessons that hold something runnable is always asked one by one.
    """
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

    def each(lessons: Iterable[Mapping[str, Any]]) -> bool:
        """One by one; False when the person quit."""
        for lesson in lessons:
            answer = _ask_one(lesson, words.get(lesson["id"]), ask, out)
            if answer == "q":
                return False
            if answer in ("k", "d"):
                (keep if answer == "k" else drop).append(lesson["id"])
        return True

    if one_by_one or len(rows) < PILES_FROM:
        each(rows)
        return decide(path, keep, drop)
    out(
        "They are sorted into piles by how often and when you said them (a rule, not a model's "
        "opinion). Read a pile, then give one answer for it."
    )
    sorted_ = piles(rows, today)
    for name, title in PILES:
        pile = sorted_[name]
        if not pile:
            continue
        out("")
        out(f"== {len(pile)} lesson{'' if len(pile) == 1 else 's'}: {title} ==")
        if name == "alone":
            if not each(pile):
                break
            continue
        for lesson in pile:
            for line in shown(lesson, words.get(lesson["id"])):
                out(line)
        ids = [lesson["id"] for lesson in pile]
        while True:
            try:
                answer = ask(
                    "  this pile: k keep all, d drop all, `k except 3 7`, `d except 4`, "
                    "o one by one, s skip, q quit: "
                )
            except EOFError:
                answer = "q"
            read = pile_answer(answer, ids)
            if read is not None:
                break
            out("  not understood (a number after `except` must be in this pile); nothing decided yet")
        what, left = read
        if what == "q":
            break
        if what == "o":
            if not each(pile):
                break
        elif what in ("k", "d"):
            (keep if what == "k" else drop).extend(i for i in ids if i not in left)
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

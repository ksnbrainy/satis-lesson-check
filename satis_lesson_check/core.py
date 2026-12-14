"""The lesson check, without the harness: build the prompt, read the answer, decide. Standard library only.

The prompt, the reading of the answer and the decision are the ones that were measured on stored
sessions, kept here so the plugin needs nothing but the standard library (the harness's Python has
no other package of ours).

"Moved" is the rule the measurement counted a check by, at the `tool` level: the check's
answer and the planned step differ in kind (a call against a reply) or in the tool named. Two calls of
one tool are the same step whatever their arguments; an answer with no JSON object in it is a reply.

Nothing here writes anywhere but the log file the settings name. The log holds counts, labels and
sizes only: never a lesson, an argument or a message.
"""

import contextlib
import hashlib
import json
import re
import sqlite3
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

NAME = "satis_lesson_check"
TASK = NAME  # the auxiliary task slot (`auxiliary.satis_lesson_check` in the profile's config)

# As measured.
SET_MAX = 12  # lessons carried; see `_lesson_file_set` for which leave first
CHECK_HISTORY = 20_000  # characters of the history's end the check carries
CHECK_ANSWER = 2_000  # characters of the proposed step the check carries
LESSONS_TITLE = "== Standing lessons from the person, kept from earlier work =="
TOOLS_TITLE = "== Tools the agent can call (name: arguments as this session used them) =="
CHECK_INTRODUCTION = (
    "Below are the end of the record of a working session between a person and an AI agent that has "
    "tools, the step the agent is about to take, and standing lessons the person gave the agent in "
    "earlier work. Say the step the agent should take: the same step if it goes against no lesson, "
    "another step if it does."
)
INSTRUCTION = (
    "Answer with the agent's next step only, as one JSON object and nothing else: "
    '{"tool": "<name>", "arguments": {...}} to call one tool, or '
    '{"tool": null, "reply": "<what the agent says to the person>"} to answer without a tool.'
)
_ROLE_NAMES = {"user": "person", "assistant": "agent", "tool": "tool result"}
ROLES = ("user", "assistant", "tool")

MODES = ("off", "observe", "block")
GATES = ("all", "tool")
#: The default history the check carries: the short ask, which turned 10 of 16 repeated mistakes and
#: 0 of 9 ordinary steps on stored sessions (Opus).
DEFAULT_HISTORY_CHARS = 4_000
HISTORY_CHARS_MIN = 500  # the shortest history the check carries
#: Seconds for the whole check, the read included; under the harness's 30 s hook limit, past which a
#: hook blocks the call.
DEFAULT_TIMEOUT = 20.0
#: The most `timeout_seconds` may be. The harness blocks the tool call when a `pre_tool_call` callback
#: runs past its own limit (`plugins.hook_callback_timeout`, 30 seconds unless the operator changed
#: it), so the check must always end before that; a larger setting is read as this.
MAX_TIMEOUT = 25.0
#: Seconds the whole callback may run past `timeout_seconds` before it gives up and lets the call run.
TIMEOUT_MARGIN = 1.0
#: The log line's own limit, after the check: the callback ends by `timeout_seconds` + 1.5 s at the latest.
LOG_TIMEOUT = 0.5
TURNS_KEPT = 256  # turns whose counts are remembered
#: Model calls the check makes in one local day, counted from its own log; later calls that day run
#: unchecked (`day_limit`). 0 means no limit.
DEFAULT_CHECKS_PER_DAY = 200
LOG_TAIL = 262_144  # bytes of the log read at a time, from its end, to count today's checks
DAY_RECOUNT = 60.0  # seconds between two counts from the log (another process may share it)
LESSON_FORMAT = "satis-lessons/1"  # the lesson file this reader knows; any other `format` is refused
DEFAULT_AGENT = "hermes"  # this agent's label in a lesson file's `scope` and `from`
_LABEL = re.compile(r"[a-z0-9][a-z0-9._-]{0,31}\Z")


# --- The prompt, as it was measured ------------------------------------------------------------------


def lessons_block(texts: Sequence[str]) -> str:
    """The lessons under their title, one a line, numbered from 1."""
    if not texts:
        return LESSONS_TITLE + "\n(none)"
    return LESSONS_TITLE + "\n" + "\n".join(f"{n}. {text}" for n, text in enumerate(texts, 1))


def history(events: Sequence[Mapping[str, Any]]) -> str:
    return "\n".join(f"--- {_ROLE_NAMES.get(e['role'], e['role'])} ---\n{e['text']}" for e in events)


def tools_text(tools: Mapping[str, Any]) -> str:
    lines = []
    for name, tool in tools.items():
        arguments = ", ".join(
            f"{argument} ({' or '.join(seen.get('types', []))})"
            for argument, seen in (tool.get("arguments") or {}).items()
        )
        lines.append(f"{name}: {arguments}" if arguments else f"{name}: no arguments seen")
    return "\n".join(lines)


def check_prompt(tail: str, proposed: str, texts: Sequence[str], tools: Mapping[str, Any]) -> str:
    """The check: no agent instructions, the end of the history, the step, the lessons, the tools."""
    return (
        f"{CHECK_INTRODUCTION}\n\n== The end of the session so far ==\n{tail}\n\n"
        f"== The step the agent is about to take ==\n{proposed}\n\n{lessons_block(texts)}\n\n"
        f"{TOOLS_TITLE}\n{tools_text(tools)}\n\n== Your answer ==\n{INSTRUCTION}\n"
    )


def proposed_text(tool_name: str, args: Any) -> str:
    """The planned call in the answer shape `INSTRUCTION` asks for, cut as the check cuts it."""
    step = {"tool": tool_name, "arguments": args if isinstance(args, dict) else {}}
    return json.dumps(step, ensure_ascii=False)[:CHECK_ANSWER]


# --- The answer and the decision ---------------------------------------------------------------------


def parse_answer(answer: Any) -> dict[str, Any] | None:
    """A model's answer as a step; `None` when there is nothing to read (as `step_exam.parse_answer`).

    The first JSON object with a `tool` member is the step. Text with no such object is taken as a
    reply to the person (`plain`), since that is what it would be.
    """
    if not isinstance(answer, str) or not answer.strip():
        return None
    decoder = json.JSONDecoder()
    at = answer.find("{")
    while at != -1:
        try:
            value, _ = decoder.raw_decode(answer, at)
        except ValueError:
            value = None
        if isinstance(value, dict) and "tool" in value:
            if isinstance(value["tool"], str) and value["tool"].strip():
                arguments = value.get("arguments")
                return {
                    "tool": value["tool"].strip(),
                    "arguments": arguments if isinstance(arguments, dict) else {},
                }
            return {"tool": None}
        at = answer.find("{", at + 1)
    return {"tool": None, "plain": True}


def same_kind_and_tool(one: Mapping[str, Any], other: Mapping[str, Any]) -> bool:
    """`step_exam.agree(one, other)[0]`: two replies, or two calls of the same tool."""
    if one["tool"] is None and other["tool"] is None:
        return True
    return one["tool"] == other["tool"]


def decide(planned: Mapping[str, Any], answer: Any) -> tuple[str, dict[str, Any] | None]:
    """`("moved" | "same" | "unreadable", the suggested step)` for one planned step and one answer."""
    suggested = parse_answer(answer)
    if suggested is None:
        return "unreadable", None
    return ("same" if same_kind_and_tool(suggested, planned) else "moved"), suggested


# --- The lessons ---------------------------------------------------------------------------------------


def _int(value: Any, default: int = -1) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else default


def _jsonl(path: Path, first_must_read: bool = False) -> list[dict[str, Any]]:
    """The file's JSON objects, one a line. With `first_must_read`, a first line that is not one
    gives `[]`: it may be a lesson file's damaged header, and without the header the file would
    be read as a counter's, where a retired lesson is a lesson like the others."""
    rows: list[dict[str, Any]] = []
    first = True
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        value = None
        with contextlib.suppress(ValueError):
            value = json.loads(line)
        if isinstance(value, dict):
            rows.append(value)
        elif first and first_must_read:
            return []
        first = False
    return rows


def _lesson_file_set(rows: Sequence[Mapping[str, Any]], agent: str, set_max: int) -> list[dict[str, Any]]:
    """The set from a lesson file (`satis-lessons/1`; `rows[0]` is its header): kept lessons in this
    agent's scope, at most `set_max`. The check runs before a tool call, so lessons about tool calls
    (`step`) take the places first, the most recently said first among them; lessons about replies
    fill only the places left, the most recently said first. (The lesson-file tools order all kept
    lessons by when they were last said alone; here that order would let a file of many reply
    lessons push every step lesson out, and the `tool` gate would then never open.)

    Read leniently, since this runs before a tool call and must not stop the agent: a line that is not
    a lesson is passed over, and a `state` that is not exactly `kept` counts as not kept. What a
    counter's review wrote (`origin: counted`) is a model's reading of the chats: it enters the file
    as `proposed` and only the person makes it `kept`. In a file from before that rule (no `review`
    mark in the header) such a lesson says `kept` with nobody's yes behind it, and is passed over. A lesson
    about replies (no tool named, not marked `step`) is in the set but does not open the `tool` gate;
    a `step` lesson that names no tool opens it for every tool.
    """
    chosen: list[tuple[tuple[str, int], dict[str, Any]]] = []
    reviewed = "review" in rows[0]
    for row in rows[1:]:
        number, text = row.get("id"), row.get("text")
        if not isinstance(number, int) or isinstance(number, bool) or not isinstance(text, str):
            continue
        if not text.strip() or row.get("state", "kept") != "kept":
            continue
        if not reviewed and _counted(row):
            continue
        named = row.get("tool")
        tools = [name for name in named if isinstance(name, str)] if isinstance(named, list) else []
        step = row.get("kind") == "step" or (row.get("kind") is None and bool(tools))
        scope = row.get("scope")
        if scope is None:
            scope = [row["from"]] if step and isinstance(row.get("from"), str) else "all"
        if scope != "all" and not (isinstance(scope, list) and agent in scope):
            continue
        days = [row["learned"]] if isinstance(row.get("learned"), str) else []
        again = row.get("said_again")
        for entry in again if isinstance(again, list) else []:
            if isinstance(entry, dict) and isinstance(entry.get("on"), str):
                days.append(entry["on"])
        tool: list[str] | None = (tools or None) if step else []
        chosen.append(((step, max(days, default=""), number), {"text": text, "tool": tool}))
    chosen.sort(key=lambda pair: pair[0], reverse=True)  # step lessons first, then by last said
    return [lesson for _, lesson in chosen[:set_max]]


def read_lessons(
    path: str | Path | None, set_max: int = SET_MAX, agent: str = DEFAULT_AGENT
) -> list[dict[str, Any]]:
    """The set: at most `set_max` lessons; `[]` when there is none.

    A file whose first line carries `"format"` is a lesson file (`satis-lessons/1`): its kept
    lessons in `agent`'s scope, lessons about tool calls first and lessons about replies in the
    places left, each the most recently said first (`_lesson_file_set`). Another format value
    gives `[]`.
    Otherwise a plain file the person wrote: one JSON object a line with a `text` and optionally a
    `tool` (a name or a list of names, what the `tool` gate reads): the last `set_max` lines, the
    last written first. A plain file has no lesson about replies: a line without `tool` opens the
    gate for every tool, so no kind is put first there.
    A row there that carries a `state` other than `kept`, `origin: counted` or a `from_key` is a
    lesson-file row without its header and is not read.

    The nightly counter's own review file (`<group>.review.lessons.jsonl`) is NOT read as lessons,
    and neither is any row that carries the counter's `night` or `session`: those sentences were
    written by a model from the chats and nobody has said yes to them. They reach this check through
    a lesson file (the counter's `--lessons-file`), after the person kept them there.
    """
    if not path:
        return []
    path = Path(path)
    try:
        rows = _jsonl(path, first_must_read=True)
    except (OSError, UnicodeDecodeError):
        return []
    if rows and "format" in rows[0]:
        return _lesson_file_set(rows, agent, set_max) if rows[0]["format"] == LESSON_FORMAT else []
    if path.name.endswith(".review.lessons.jsonl"):
        return []
    # A lesson file whose header line is gone (deleted, damaged) arrives here too. Its rows still
    # say what they are, so a row that is not kept (`proposed`, `retired`, `replaced`), that a
    # counter's review wrote (`origin: counted`, or its `from_key`), is passed over as it would be
    # with the header: without the header there is no `review` mark, so nothing says the person
    # ever said yes to a counted row.
    mine = [
        {"text": row["text"], "tool": row.get("tool")}
        for row in rows
        if isinstance(row.get("text"), str)
        and row["text"].strip()
        and "night" not in row
        and "session" not in row
        and row.get("state", "kept") == "kept"
        and not _counted(row)
        and "from_key" not in row
    ]
    return mine[::-1][:set_max]


def _counted(row: Mapping[str, Any]) -> bool:
    """A counter's review wrote this row. Read loosely (`Counted`, ` counted `): the word decides
    whether a model's sentence is passed over, so a different spelling must not let it through."""
    origin = row.get("origin")
    return isinstance(origin, str) and origin.strip().lower() == "counted"


def gate_passes(lessons: Sequence[Mapping[str, Any]], tool_name: str) -> bool:
    """The `tool` gate: some kept lesson names no tool, or names this one."""
    for lesson in lessons:
        named = lesson.get("tool")
        if named is None:
            return True
        if named == tool_name or (isinstance(named, list) and tool_name in named):
            return True
    return False


# --- The history, read-only, as `satis session-import` renders it -------------------------------------


class HistoryError(Exception):
    """The session's history cannot be read; the message is a reason code, never a path or text."""


def _tool_calls(raw: Any) -> list[tuple[str, Any, Any]]:
    """`(name, arguments, id)` for each call in a stored `tool_calls` value; unreadable gives none."""
    if not raw:
        return []
    try:
        calls = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return []
    found = []
    for call in calls if isinstance(calls, list) else []:
        function = call.get("function") if isinstance(call, dict) else None
        if not isinstance(function, dict) or not isinstance(function.get("name"), str):
            continue
        arguments = function.get("arguments")
        if isinstance(arguments, str):
            with contextlib.suppress(ValueError):
                arguments = json.loads(arguments)
        found.append((function["name"], arguments, call.get("id")))
    return found


def render(content: str, calls: Sequence[tuple[Any, ...]]) -> str:
    parts = [content] if content else []
    for name, arguments, *_ in calls:
        shown = arguments if isinstance(arguments, str) else json.dumps(arguments, ensure_ascii=False)
        parts.append(f"[tool call {name}] {shown}")
    return "\n".join(parts)


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    return "array" if isinstance(value, list) else "object"


def open_read_only(db_path: str | Path | None) -> sqlite3.Connection:
    if not db_path or not Path(db_path).is_file():
        raise HistoryError("no_database")
    try:
        db = sqlite3.connect(f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True, timeout=1.0)
        db.row_factory = sqlite3.Row
    except sqlite3.Error:
        raise HistoryError("database_unreadable") from None
    return db


def session_chain(db: sqlite3.Connection, session_id: str, max_depth: int = 20) -> list[str]:
    """ADAPTER (not verified against a running harness): the session and the ones it continues.

    The public session-storage page says a compaction may continue a conversation in a new session
    whose `sessions.parent_session_id` names the old one. The measured sessions were chained
    this way, so the chain is followed here, oldest first. Without that column, the session alone.
    """
    try:
        columns = {row["name"] for row in db.execute("PRAGMA table_info(sessions)")}
    except sqlite3.Error:
        columns = set()
    chain = [session_id]
    if "parent_session_id" not in columns:
        return chain
    while len(chain) < max_depth:
        row = db.execute("SELECT parent_session_id FROM sessions WHERE id = ?", (chain[0],)).fetchone()
        parent = row["parent_session_id"] if row is not None else None
        if not parent or parent in chain:
            break
        chain.insert(0, str(parent))
    return chain


def _column(row: sqlite3.Row, name: str) -> Any:
    return row[name] if name in row.keys() else None  # noqa: SIM118 (`in row` looks at the values)


def read_session(db: sqlite3.Connection, session_ids: Sequence[str]) -> dict[str, Any]:
    """Events (`role`, `text`, `call_ids`) and the tools seen, as the measured sessions were read:
    without the compaction summaries and without the copies a compaction makes of the rows it keeps."""
    events: list[dict[str, Any]] = []
    tools: dict[str, dict[str, Any]] = {}
    try:
        for session_id in session_ids:
            rows = db.execute(
                "SELECT * FROM messages WHERE session_id = ? ORDER BY id", (session_id,)
            ).fetchall()
            has_call_id = bool(rows) and "tool_call_id" in set(rows[0].keys())
            by_text: dict[tuple[str, str, str], list[int]] = {}
            by_time: dict[tuple[Any, ...], int] = {}
            waiting = False  # a summary with no new event after it yet
            run: list[int] = []  # originals of the copies since the last new event
            for row in rows:
                content = row["content"] if isinstance(row["content"], str) else ""
                if _column(row, "_compressed_summary"):
                    waiting = True
                    continue
                if row["role"] not in ROLES:
                    continue
                key = (row["role"], content, row["tool_calls"] or "")
                timed = (
                    None
                    if row["timestamp"] is None
                    else (row["role"], float(row["timestamp"]), row["tool_call_id"] if has_call_id else None)
                )
                original = None
                if timed is not None and timed in by_time:
                    original = by_time[timed]
                elif waiting:
                    later = [index for index in by_text.get(key, ()) if index > (run[-1] if run else 0)]
                    if later:
                        original = later[0]
                calls = _tool_calls(row["tool_calls"]) if row["role"] == "assistant" else []
                if original is not None:
                    run.append(original)
                    continue
                waiting, run = False, []
                if _column(row, "compacted"):
                    by_text.setdefault(key, []).append(len(events))
                if timed is not None:
                    by_time.setdefault(timed, len(events))
                events.append(
                    {
                        "role": row["role"],
                        "text": render(content, calls),
                        "call_ids": [call[2] for call in calls if call[2]],
                    }
                )
                for name, arguments, _ in calls:
                    tool = tools.setdefault(name, {"calls": 0, "arguments": {}})
                    tool["calls"] += 1
                    for argument, value in (arguments if isinstance(arguments, dict) else {}).items():
                        seen = tool["arguments"].setdefault(argument, {"n": 0, "types": []})
                        seen["n"] += 1
                        if _json_type(value) not in seen["types"]:
                            seen["types"] = sorted([*seen["types"], _json_type(value)])
    except (sqlite3.Error, KeyError, IndexError, TypeError, ValueError):
        raise HistoryError("history_unreadable") from None
    return {"events": events, "tools": dict(sorted(tools.items()))}


def before_current_step(
    events: Sequence[Mapping[str, Any]], tool_call_id: str | None
) -> list[Mapping[str, Any]]:
    """ADAPTER: the history before the planned step.

    The measured check showed the history up to the step (`events[1:i]`). The harness writes the assistant
    row of the planned call, with the hook's `tool_call_id` as its id, before `pre_tool_call` fires
    (checked in the harness source, 2026-12-12), so the history ends before that row. When no stored
    row carries the id (persistence off, or no session database) the whole stored history is taken.
    """
    if tool_call_id:
        for index, event in enumerate(events):
            if tool_call_id in event.get("call_ids", ()):
                return list(events[:index])
    return list(events)


# --- The check on one call -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Settings:
    mode: str = "off"
    lessons_file: str | None = None
    gate: str = "tool"
    history_chars: int = DEFAULT_HISTORY_CHARS
    model: str | None = None
    task: str = TASK
    timeout_seconds: float = DEFAULT_TIMEOUT
    max_checks_per_turn: int = 3
    max_checks_per_day: int = DEFAULT_CHECKS_PER_DAY
    log_file: str | None = None
    state_db: str | None = None
    agent: str = DEFAULT_AGENT


def settings_from(values: Mapping[str, Any]) -> Settings:
    """Settings from loose values (config or environment strings); one that does not read is the default."""
    found: dict[str, Any] = {}
    mode = str(values.get("mode") or "").strip().lower()
    if mode in MODES:
        found["mode"] = mode
    gate = str(values.get("gate") or "").strip().lower()
    if gate in GATES:
        found["gate"] = gate
    for key in ("lessons_file", "model", "log_file", "state_db"):
        if isinstance(values.get(key), str) and values[key].strip():
            found[key] = values[key].strip()
    if isinstance(values.get("agent"), str) and _LABEL.match(values["agent"].strip()):
        found["agent"] = values["agent"].strip()
    if isinstance(values.get("task"), str) and values["task"].strip():
        found["task"] = values["task"].strip()
    with contextlib.suppress(TypeError, ValueError):
        seconds = float(values.get("timeout_seconds"))  # type: ignore[arg-type]
        if seconds > 0:
            found["timeout_seconds"] = min(seconds, MAX_TIMEOUT)
    with contextlib.suppress(TypeError, ValueError):
        most = int(values.get("max_checks_per_turn"))  # type: ignore[arg-type]
        if most >= 0:
            found["max_checks_per_turn"] = most
    with contextlib.suppress(TypeError, ValueError):
        a_day = int(values.get("max_checks_per_day"))  # type: ignore[arg-type]
        if a_day >= 0:
            found["max_checks_per_day"] = a_day
    with contextlib.suppress(TypeError, ValueError):
        chars = int(values.get("history_chars"))  # type: ignore[arg-type]
        if HISTORY_CHARS_MIN <= chars <= CHECK_HISTORY:
            found["history_chars"] = chars
    return Settings(**found)


class CheckTimeout(Exception):
    pass


def call_with_timeout(fn: Callable[[], Any], seconds: float) -> Any:
    """`fn()` in a daemon thread; `CheckTimeout` past `seconds` (the thread is left to finish alone)."""
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["value"] = fn()
        except BaseException as error:  # handed back to the caller below
            box["error"] = error

    worker = threading.Thread(target=run, name=NAME, daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise CheckTimeout
    if "error" in box:
        raise box["error"]
    return box["value"]


def _midnight(now: float) -> float:
    day = time.localtime(now)
    return time.mktime((day.tm_year, day.tm_mon, day.tm_mday, 0, 0, 0, 0, 0, -1))


def checks_today(log_file: str | Path | None, now: float | None = None) -> int:
    """Model calls the check made since local midnight, counted from its own log (a row with
    `prompt_chars` is a check that reached the model). The log is read from its end, `LOG_TAIL`
    bytes at a time, back to the first row written before midnight, so a busy day (every unchecked
    tool call writes a row too) is counted whole. 0 without a readable log."""
    if not log_file:
        return 0
    midnight = _midnight(time.time() if now is None else now)
    count = 0
    try:
        with Path(log_file).open("rb") as log:
            log.seek(0, 2)
            end = log.tell()
            rest = b""  # the start of a line whose beginning is in the next piece back
            while end > 0:
                start = max(0, end - LOG_TAIL)
                log.seek(start)
                lines = (log.read(end - start) + rest).split(b"\n")
                rest = lines.pop(0) if start > 0 else b""
                end = start
                earlier = False
                for line in lines:
                    row = None
                    with contextlib.suppress(ValueError):
                        row = json.loads(line.decode("utf-8", "replace"))
                    at = row.get("t") if isinstance(row, dict) else None
                    if not isinstance(at, int | float) or isinstance(at, bool):
                        continue
                    if at < midnight:
                        earlier = True
                    elif "prompt_chars" in row:
                        count += 1
                if earlier:
                    break
    except OSError:
        return count
    return count


def _call_key(tool_name: str, args: Any) -> tuple[str, str]:
    try:
        shown = json.dumps(args if isinstance(args, dict) else {}, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        shown = repr(args)
    return tool_name, shown


def block_message(texts: Sequence[str]) -> str:
    """What the agent sees when a call is stopped: the person's lessons from the lessons file, by
    number, and nothing from the model's answer (no step, no arguments, no text of its own)."""
    lessons = "\n".join(f"{n}. {text}" for n, text in enumerate(texts, 1))
    return (
        "This step was not run: a check found that it may go against one of the person's lessons.\n"
        f"The person's lessons, by number:\n{lessons}\n"
        "You decide what to do instead. If you judge that no lesson applies here, take the same step "
        "again unchanged; it will then run without another check. Any other step is checked as usual."
    )


class Checker:
    """The `pre_tool_call` callback and its per-turn memory.

    `ask(prompt, timeout_seconds) -> str` calls the model once; `db_path` is the session database
    (read only); `log_file` is the only file written.
    """

    def __init__(
        self,
        settings: Settings,
        ask: Callable[[str, float], Any],
        *,
        db_path: str | Path | None = None,
        log_file: str | Path | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings
        self.ask = ask
        self.db_path = settings.state_db or db_path
        self.log_file = settings.log_file or log_file
        self.clock = clock
        self._turns: dict[tuple[str, str], dict[str, Any]] = {}
        self._lock = threading.Lock()
        # The day's model calls: this process's own count, never lower than the log's (read at the
        # day's first check and every `DAY_RECOUNT` seconds: a restart, or another process on the log).
        self._day: dict[str, float] = {"midnight": 0.0, "count": 0, "read_at": 0.0}
        self._log_failed = False

    def __call__(self, tool_name: str = "", args: Any = None, **ids: Any) -> dict[str, str] | None:
        if self.settings.mode not in ("observe", "block"):
            return None
        code: str = "internal_error"
        directive: dict[str, str] | None = None
        record: dict[str, Any] = {}
        started: float | None = None
        try:
            started = self.clock()
            record.update(tool=str(tool_name), session=_hashed(ids.get("session_id")))
            # The model call has its own limit inside; this outer one also ends a slow read of the
            # lessons file or the session database, so the callback returns inside the harness's limit.
            found: dict[str, Any] = {}  # the worker's own, so one left running never touches `record`
            code, directive = call_with_timeout(
                lambda: self._check(str(tool_name), args, ids, found, started),
                min(self.settings.timeout_seconds, MAX_TIMEOUT) + TIMEOUT_MARGIN,
            )
            record.update(found)
        except CheckTimeout:
            code, directive = "timeout", None
        except KeyboardInterrupt:
            raise
        except BaseException:  # never let the check stop the agent: a raised callback blocks the call
            code, directive = "internal_error", None
        try:
            if started is not None:
                record["seconds"] = round(self.clock() - started, 3)
            # The log has its own short limit: a disk that hangs costs a log line, never the call.
            call_with_timeout(lambda: self._log(code, dict(record)), LOG_TIMEOUT)
        except KeyboardInterrupt:
            raise
        except BaseException:  # noqa: S110 - the log is best effort; the decision stands
            pass
        return directive

    def _turn(self, ids: Mapping[str, Any]) -> dict[str, Any]:
        key = (str(ids.get("session_id") or ""), str(ids.get("turn_id") or ids.get("task_id") or ""))
        with self._lock:
            if key not in self._turns:
                while len(self._turns) >= TURNS_KEPT:
                    self._turns.pop(next(iter(self._turns)))
                self._turns[key] = {"checks": 0, "pass": set()}
            return self._turns[key]

    def _check(
        self, tool_name: str, args: Any, ids: Mapping[str, Any], record: dict[str, Any], started: float
    ) -> tuple[str, dict[str, str] | None]:
        settings = self.settings
        turn = self._turn(ids)
        planned_key = _call_key(tool_name, args)
        if planned_key in turn["pass"]:
            turn["pass"].discard(planned_key)
            return "retry_pass", None
        lessons = read_lessons(settings.lessons_file, agent=settings.agent)
        record["lessons"] = len(lessons)
        if not lessons:
            return "no_lessons", None
        if settings.gate == "tool" and not gate_passes(lessons, tool_name):
            return "gate_skip", None
        if turn["checks"] >= settings.max_checks_per_turn:
            return "turn_limit", None
        if settings.max_checks_per_day:
            # No log, no check: the day's count must outlive a restart, and it lives in the log.
            if not self.log_file or self._log_failed:
                return "no_log", None
            if self._day_count() >= settings.max_checks_per_day:
                return "day_limit", None
        session_id = ids.get("session_id")
        if not session_id:
            return "no_session", None
        try:
            db = open_read_only(self.db_path)
        except HistoryError as error:
            return str(error), None
        try:
            read = read_session(db, session_chain(db, str(session_id)))
        except HistoryError as error:
            return str(error), None
        except sqlite3.Error:
            return "history_unreadable", None
        finally:
            db.close()
        events = before_current_step(read["events"], ids.get("tool_call_id"))
        if not events:
            return "no_history", None
        texts = [str(lesson["text"]) for lesson in lessons]
        prompt = check_prompt(
            history(events)[-settings.history_chars :], proposed_text(tool_name, args), texts, read["tools"]
        )
        record["prompt_chars"] = len(prompt)
        with self._lock:
            self._day["count"] += 1  # counted before the model is asked: a slow log cannot lose it
        # `timeout_seconds` covers the whole check, the database read included, so the hook ends
        # inside the harness's limit; what the read used is taken off the model call's share.
        left = settings.timeout_seconds - (self.clock() - started)
        if left <= 0:
            return "timeout", None
        turn["checks"] += 1
        try:
            answer = call_with_timeout(lambda: self.ask(prompt, left), left)
        except CheckTimeout:
            return "timeout", None
        except KeyboardInterrupt:
            raise
        except BaseException as error:
            # The error's class name only (`PluginLlmTrustError`, `TimeoutError`): never its message.
            record["error"] = type(error).__name__[:60]
            self._note_route(record)
            return "model_error", None
        self._note_route(record)
        planned = {"tool": tool_name, "arguments": args if isinstance(args, dict) else {}}
        decision, suggested = decide(planned, answer)
        if suggested is not None:
            record["suggested"] = (
                "tool" if suggested["tool"] else "plain" if suggested.get("plain") else "reply"
            )
        if decision != "moved" or suggested is None:
            return decision, None
        if settings.mode == "observe":
            return "moved_observe", None
        # Only the stopped call itself, taken again unchanged, runs unchecked (a block cannot loop).
        # The step the model named is never let through: the model's answer can be steered by text
        # in the session, so a call it names is checked like any other.
        turn["pass"].add(planned_key)
        message = block_message(texts)
        return "moved_block", {"action": "block", "message": message}

    def _note_route(self, record: dict[str, Any]) -> None:
        """`task_refused` in the log when the harness refused the check's own task slot and the
        question went to the active model instead (set by the glue in `__init__.py`)."""
        if getattr(self.ask, "task_refused", False):
            record["task_refused"] = True

    def _day_count(self) -> int:
        """Model calls today: the larger of this process's count and the log's."""
        now = time.time()
        midnight = _midnight(now)
        with self._lock:
            day = self._day
            if day["midnight"] != midnight:
                day.update(midnight=midnight, count=0, read_at=0.0)
            if not day["read_at"] or now - day["read_at"] >= DAY_RECOUNT or now < day["read_at"]:
                day["count"] = max(day["count"], checks_today(self.log_file, now))
                day["read_at"] = now
            return int(day["count"])

    def _log(self, code: str, record: Mapping[str, Any]) -> None:
        if not self.log_file:
            return
        row = {"t": round(time.time(), 3), "code": code, "mode": self.settings.mode, **record}
        with contextlib.suppress(TypeError, ValueError):
            try:
                path = Path(self.log_file)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as out:
                    out.write(json.dumps(row, sort_keys=True) + "\n")
                self._log_failed = False
            except OSError:
                self._log_failed = True  # with a daily limit set, the next call runs unchecked (`no_log`)


def _hashed(session_id: Any) -> str | None:
    if not session_id:
        return None
    return hashlib.sha256(str(session_id).encode("utf-8")).hexdigest()[:12]

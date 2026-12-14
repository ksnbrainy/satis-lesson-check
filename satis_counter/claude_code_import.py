"""Read Claude Code's stored session files (read-only, named folders only).

Vendored from Satis by the add-on's build: only what the nightly counter uses. Do not edit here.
"""

import hashlib
import json
import re
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from .session_import import SessionGoneError, SessionImportError, _json_type, _render

#: The four numbers a model call records, as the files name them.
USAGE = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


#: The model name on an answer the program itself inserted (an error notice, for one; its token
#: counts are all zero; seen on one real record, 2026-12-13). Its text stays in the conversation,
#: as the person saw it; it is not a model call and carries no cost row.
NOT_A_MODEL = "<synthetic>"


def _lines(path: Path) -> Iterator[dict[str, Any] | None]:
    """Each line as an object, or None for one that is not (a line still being written, say)."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                if not raw.strip():
                    continue
                try:
                    line = json.loads(raw)
                except ValueError:
                    yield None
                    continue
                yield line if isinstance(line, dict) else None
    except OSError as error:
        # A session file's name is the session's id, and a helper's file lies in a folder of that
        # name: an error names the project folder and a hash, as the cost file does.
        helper = path.parent.name == "subagents"
        session = path.parent.parent.name if helper else path.stem
        folder = path.parent.parent.parent if helper else path.parent
        name = hashlib.sha256(session.encode("utf-8")).hexdigest()[:12]
        what = "a helper agent's file of session" if helper else "session file"
        raise SessionImportError(
            f"{folder}: {what} {name} (a hash) cannot be read ({type(error).__name__})"
        ) from None


def _time(line: dict[str, Any]) -> float | None:
    stamp = line.get("timestamp")
    if not isinstance(stamp, str):
        return None
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _is_turn(line: dict[str, Any] | None) -> bool:
    """A line of the conversation itself: the person's, a tool's or the model's; not a helper's."""
    return (
        line is not None
        and line.get("type") in ("user", "assistant")
        and isinstance(line.get("message"), dict)
        and not line.get("isSidechain")
    )


# A `user` text block that is wholly these was written by the program, not typed: the word that
# a background command ended, a reminder, a local or shell command's output or its caveat, the
# mark of an interruption. On three real folders (counted 2026-12-14, numbers only) 156 blocks
# were wholly such a wrapper and 5 of them carried `isMeta`, so the mark alone does not find
# them. The match is one or more WHOLE wrappers with nothing but blank space between them, and a
# wrapper's body never holds its own closing tag: so `[wrapper] a person's sentence [wrapper]`
# is the person's message and is kept whole, as is a message that quotes a wrapper. What a
# person typed after a slash command, or as a shell command, is not in the list.
_WRAPPER = (
    r"<(task-notification|system-reminder|local-command-stdout|local-command-stderr"
    r"|local-command-caveat|bash-stdout|bash-stderr)>(?:(?!</\1>).)*</\1>"
)


_PROGRAM_NOTE = re.compile(
    rf"(?:\s*(?:{_WRAPPER}|\[Request interrupted by user[^\]\n]*\]))+\s*",
    re.DOTALL,
)


def _scripted(entrypoints: set[str]) -> bool:
    """Started by a script: every `entrypoint` seen begins with `sdk-`, and at least one was seen."""
    return bool(entrypoints) and all(value.startswith("sdk-") for value in entrypoints)


def _text(content: Any) -> str:
    """The text of a `content` value: a text, or a list of blocks (text kept, anything else named)."""
    if isinstance(content, str):
        return content
    parts = []
    for block in content if isinstance(content, list) else []:
        if isinstance(block, dict) and isinstance(block.get("text"), str):
            parts.append(block["text"])
        elif isinstance(block, dict) and isinstance(block.get("type"), str):
            parts.append(f"[{block['type'][:40]}]")
    return "\n".join(parts)


def _numbers(usage: Any) -> dict[str, int]:
    """The four token counts of one answer's `usage`, those that are whole numbers."""
    return {
        name: value
        for name in USAGE
        if isinstance(value := (usage if isinstance(usage, dict) else {}).get(name), int)
        and not isinstance(value, bool)
    }


def _answers(lines: Iterator[dict[str, Any] | None], *, helpers_only: bool) -> list[dict[str, Any]]:
    """`{"id", "t", "model", "usage"}` for each model answer among the lines, taken once (an
    answer is stored as several lines that repeat its usage: the last is kept). Only the id,
    the time, the model's name and the four numbers are looked at."""
    found: dict[str, dict[str, Any]] = {}
    for line in lines:
        if line is None or line.get("type") != "assistant" or not isinstance(line.get("message"), dict):
            continue
        if helpers_only and not line.get("isSidechain"):
            continue
        message = line["message"]
        key = message.get("id")
        if not isinstance(key, str):
            continue  # no id: it cannot be told from a copy of itself
        answer = found.setdefault(key, {"id": key, "t": _time(line), "model": None, "usage": {}})
        if isinstance(message.get("model"), str):
            answer["model"] = message["model"]
        answer["usage"] = _numbers(message.get("usage")) or answer["usage"]
    return [answer for answer in found.values() if answer["usage"] and answer["model"] != NOT_A_MODEL]


def usage_only(path: Path | str) -> list[dict[str, Any]]:
    """The usage of every model answer one file holds: numbers, model name and time, no text."""
    return _answers(_lines(Path(path)), helpers_only=False)


class Scan:
    """The session files of the named folders: listed once, loaded one at a time."""

    def __init__(self, folders: Sequence[Path | str]) -> None:
        if not folders:
            raise SessionImportError(
                "no project folder named: name each one to read; none is read by default"
            )
        self._folders = [Path(folder) for folder in folders]
        self._files: dict[str, Path] = {}
        self._copies: dict[str, set[str]] = {}
        found = []
        for folder in map(Path, folders):
            if not folder.is_dir():
                raise SessionImportError(f"{folder}: no such folder")
            for path in sorted(folder.glob("*.jsonl")):
                if path.name.startswith("agent-") or not path.is_file() or path.stem in self._files:
                    continue
                times = [_time(line) for line in _lines(path) if _is_turn(line)]
                start = next((t for t in times if t is not None), None)
                if start is None:
                    continue  # no line of a conversation with a time: nothing to place in order
                self._files[path.stem] = path
                found.append((start, len(times), path.stem))
        # A resumed session may be stored again in a new file under the same line ids: a line
        # belongs to the earliest-started file that holds it (of two that start together, the
        # shorter), and a session starts at the first line that is its own.
        seen: set[str] = set()
        starts = []
        scripted: dict[str, bool] = {}
        for _, _, session_id in sorted(found):
            own, start = set(), None
            entrypoints: set[str] = set()
            for line in _lines(self._files[session_id]):
                if _is_turn(line) and isinstance(line.get("uuid"), str):
                    own.add(line["uuid"])
                if _is_turn(line) and line.get("uuid") not in seen:
                    if start is None:
                        start = _time(line)
                    if isinstance(line.get("entrypoint"), str):
                        entrypoints.add(line["entrypoint"])
            scripted[session_id] = _scripted(entrypoints)
            self._copies[session_id] = own & seen
            seen |= own
            if start is None:
                del self._files[session_id]  # nothing in it that an earlier file does not hold
            else:
                starts.append((start, session_id))
        #: `{"id", "start", "scripted"}` for each session, in order of start.
        self.sessions = [
            {"id": session_id, "start": start, "scripted": scripted[session_id]}
            for start, session_id in sorted(starts)
        ]

    def helper_files(self) -> list[Path]:
        """The helper agents' files beside the sessions read, by name only (none is opened): a
        file `agent-*.jsonl` in a named folder, or in `<session id>/subagents/` below it."""
        found: list[Path] = []
        for folder in self._folders:
            found += [path for path in sorted(folder.glob("agent-*.jsonl")) if path.is_file()]
            for session_id, session in sorted(self._files.items()):
                if session.parent == folder:
                    below = folder / session_id / "subagents"
                    found += [path for path in sorted(below.glob("agent-*.jsonl")) if path.is_file()]
        return found

    def load(self, session_id: str, *, label: str) -> dict[str, Any]:
        """One session as `session_import.load` gives it, with `calls` and what was left out."""
        path = self._files.get(session_id)
        if path is None or not path.is_file():
            raise SessionGoneError("no session file with the id given in the folders named")
        copies = self._copies.get(session_id, set())
        events: list[dict[str, Any]] = [{"role": "system", "text": "", "t": None}]
        summaries: list[dict[str, Any]] = []
        tools: dict[str, dict[str, Any]] = {}
        answers: dict[str, dict[str, Any]] = {}  # message id -> its event, blocks and usage
        left_out = {"unread": 0, "copies": 0, "helper": 0, "notes": 0, "other": 0}
        for line in _lines(path):
            if line is None:
                left_out["unread"] += 1
                continue
            if line.get("isSidechain"):
                left_out["helper"] += 1
                continue
            if not _is_turn(line):
                left_out["other"] += 1
                continue
            if line.get("uuid") in copies:
                left_out["copies"] += 1
                continue
            t, message = _time(line), line["message"]
            content = message.get("content")
            if line["type"] == "user":
                if line.get("isCompactSummary"):
                    text = _text(content)
                    summaries.append(
                        {"t": t, "text": text, "before_i": None}
                        | {"kept_before": [], "kept_after": [], "kept_text": {}}
                    )  # fmt: skip
                    continue
                if line.get("isMeta"):
                    left_out["notes"] += 1
                    continue
                said = []
                for block in content if isinstance(content, list) else [{"type": "text", "text": content}]:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "tool_result":
                        if said:
                            self._event(events, summaries, "user", "\n".join(said), t)
                            said = []
                        self._event(events, summaries, "tool", _text(block.get("content")), t)
                    elif isinstance(block.get("text"), str):
                        if _PROGRAM_NOTE.fullmatch(block["text"].strip()):
                            left_out["notes"] += 1
                        else:
                            said.append(block["text"])
                    elif isinstance(block.get("type"), str):
                        said.append(f"[{block['type'][:40]}]")
                if said:
                    self._event(events, summaries, "user", "\n".join(said), t)
                continue
            key = message.get("id") if isinstance(message.get("id"), str) else f"line {len(answers)}"
            answer = answers.get(key)
            if answer is None:
                answer = answers[key] = {
                    "event": self._event(events, summaries, "assistant", "", t),
                    "said": [],
                    "calls": [],
                    "model": None,
                    "usage": None,
                }
            for block in content if isinstance(content, list) else [{"type": "text", "text": content}]:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and isinstance(block.get("name"), str):
                    answer["calls"].append((block["name"], block.get("input")))
                elif block.get("type") == "text" and isinstance(block.get("text"), str):
                    answer["said"].append(block["text"])
            if isinstance(message.get("model"), str):
                answer["model"] = message["model"]
            if isinstance(message.get("usage"), dict):
                answer["usage"] = message["usage"]
        calls = []
        for answer in answers.values():
            event, made = answer["event"], answer["calls"]
            event["text"] = _render("\n".join(answer["said"]), made)
            if made:
                event["tool"] = made[0][0]
                event["calls"] = [
                    [name, json.dumps(arguments, ensure_ascii=False, sort_keys=True)]
                    for name, arguments in made
                ]
            for name, arguments in made:
                tool = tools.setdefault(name, {"calls": 0, "arguments": {}})
                tool["calls"] += 1
                for argument, value in (arguments if isinstance(arguments, dict) else {}).items():
                    seen = tool["arguments"].setdefault(argument, {"n": 0, "types": []})
                    seen["n"] += 1
                    if _json_type(value) not in seen["types"]:
                        seen["types"] = sorted([*seen["types"], _json_type(value)])
            usage = _numbers(answer["usage"])
            if usage and answer["model"] != NOT_A_MODEL:
                calls.append({"event": event, "t": event["t"], "model": answer["model"], "usage": usage})
        for i, event in enumerate(events):
            event["session"], event["i"] = label, i
        for call in calls:
            call["i"] = call.pop("event")["i"]
        for n, cut in enumerate(summaries):
            cut.update(session=label, n=n, chars=len(cut["text"]))
        return {
            "events": events,
            "cuts": sorted(cut["before_i"] for cut in summaries if cut["before_i"] is not None),
            "summaries": summaries,
            "copies": {"exact": 0, "timed": 0, "timed_other_text": 0, "original_unmarked": 0},
            "tools": dict(sorted(tools.items())),
            "calls": calls,
            "helper_calls": _answers(_lines(path), helpers_only=True),
            "left_out": left_out,
        }

    @staticmethod
    def _event(
        events: list[dict[str, Any]], summaries: list[dict[str, Any]], role: str, text: str, t: float | None
    ) -> dict[str, Any]:
        for cut in summaries:
            if cut["before_i"] is None:
                cut["before_i"] = len(events)
        event = {"role": role, "text": text, "t": t}
        events.append(event)
        return event


def attach(found: list[dict[str, Any]], calls: Sequence[dict[str, Any]]) -> None:
    """Each step given the usage its own answer recorded (by event, not by nearness in time)."""
    by_event = {call["i"]: (n, call) for n, call in enumerate(calls)}
    for step in found:
        if step["i"] in by_event:
            n, call = by_event[step["i"]]
            step["call"] = {"n": n, "model": call.get("model"), "usage": dict(call["usage"])}

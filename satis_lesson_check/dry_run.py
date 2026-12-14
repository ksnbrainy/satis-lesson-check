"""What the lesson check would do with your lesson file, without Hermes and without a model.

    python3 dry_run.py --lessons-file FILE [--tool terminal] [--gate tool] [--agent hermes]

Reads the lesson file the way the plugin does and prints counts: how many lessons the check would
carry, which tools would be checked, and the size of the question one check would send for a made-up
call. No model call, no connection, nothing written, no lesson text printed. Standard library only.
"""

from __future__ import annotations

import sys

if sys.version_info < (3, 10):  # noqa: UP036 - before anything a 3.9 cannot read (stock macOS `python3` is 3.9)
    sys.exit(
        "dry_run.py needs Python 3.10 or later (this one is "
        f"{sys.version_info[0]}.{sys.version_info[1]}). Run it with the Python that Hermes runs on, "
        "for example python3.12 dry_run.py ..."
    )

import argparse
import importlib.util
from collections import Counter
from pathlib import Path
from typing import Any


def _core() -> Any:
    name = "satis_lesson_check_core"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name("core.py"))
    if spec is None or spec.loader is None:
        raise ImportError("core.py cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def report(lessons_file: str, tool: str, gate: str, agent: str, history_chars: int) -> tuple[int, list[str]]:
    """`(exit code, lines)`: 0 when a call of `tool` would be checked, 1 when it would not."""
    core = _core()
    path = Path(lessons_file).expanduser()
    lines: list[str] = []
    if not path.is_file():
        return 1, [f"No file at {path}: with no lesson file the check does nothing (no_lessons)."]
    try:
        rows = core._jsonl(path, first_must_read=True)
    except (OSError, UnicodeDecodeError):
        return 1, ["The file cannot be read as text: the check would do nothing (no_lessons)."]
    headed = bool(rows) and "format" in rows[0]
    if headed and rows[0]["format"] != core.LESSON_FORMAT:
        return 1, [f"The file's format is not {core.LESSON_FORMAT}: the check reads nothing from it."]
    body = rows[1:] if headed else rows
    states = Counter(str(row.get("state", "kept")) for row in body if isinstance(row.get("text"), str))
    lines.append(
        f"File: {'a lesson file (' + core.LESSON_FORMAT + ')' if headed else 'a plain file'}, "
        f"{sum(states.values())} lessons: "
        + (", ".join(f"{n} {state}" for state, n in sorted(states.items())) or "none")
        + "."
    )
    lessons = core.read_lessons(path, agent=agent)
    lines.append(
        f"The check would carry {len(lessons)} of them "
        f"(kept by you, for agent '{agent}', at most {core.SET_MAX})."
    )
    if not lessons:
        if states.get("kept") and (not headed or "review" in rows[0]):
            lines.append(
                f"{states['kept']} lessons are kept but none is for agent '{agent}' (their `scope` "
                "names other agents) or none can be read: nothing here waits for a review."
            )
        elif states.get("proposed"):
            lines.append(
                f"{states['proposed']} are proposed and wait for your yes or no: "
                "the `review` command does that (the front page gives the line). "
                "Until then the check has nothing to read."
            )
        if headed and "review" not in rows[0] and states.get("kept"):
            lines.append(
                "This file was written before lessons were reviewed: lessons a counter wrote are not "
                "read until you review them."
            )
        lines.append(f"Result: a call of '{tool}' would run unchecked (no_lessons). No model call.")
        return 1, lines
    every = sum(1 for lesson in lessons if lesson.get("tool") is None)
    named = sorted(
        {
            name
            for lesson in lessons
            for name in (
                [lesson["tool"]] if isinstance(lesson.get("tool"), str) else lesson.get("tool") or []
            )
            if isinstance(name, str)
        }
    )
    never = sum(1 for lesson in lessons if lesson.get("tool") == [])
    shown = ", ".join(repr(name)[1:-1] for name in named[:20]) or "none"
    lines.append(
        f"Of these: {every} open the check for every tool, {never} are about replies and open it for "
        f"none, the rest name tools: {shown}."
    )
    checked = gate == "all" or core.gate_passes(lessons, tool)
    if gate == "all":
        lines.append("Gate 'all': every tool call is checked, one model call each.")
    elif every:
        lines.append(
            "Gate 'tool': because some lesson names no tool, EVERY tool call is checked, one model call each."
        )
    else:
        lines.append("Gate 'tool': only calls of the tools named above are checked.")
    prompt = core.check_prompt(
        "x" * history_chars,
        core.proposed_text(tool, {"made_up": "argument"}),
        [str(lesson["text"]) for lesson in lessons],
        {tool: {"arguments": {"made_up": {"types": ["string"]}}}},
    )
    lines.append(
        f"One check would send about {len(prompt):,} characters (roughly {len(prompt) // 4:,} tokens) "
        f"with {history_chars:,} characters of session history, and read a short answer."
    )
    limit = core.DEFAULT_CHECKS_PER_DAY
    lines.append(
        f"Limits unless you change them: 3 checks a turn, {limit} a day "
        f"(about {limit * (len(prompt) // 4):,} tokens a day at most)."
    )
    lines.append(
        f"Result: a call of '{tool}' would be {'CHECKED' if checked else 'run unchecked (gate_skip)'}. "
        "No model call was made and nothing was written."
    )
    return (0 if checked else 1), lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--lessons-file", required=True)
    parser.add_argument("--tool", default="terminal", help="the tool of the made-up call (default: terminal)")
    parser.add_argument("--gate", default="tool", choices=["tool", "all"])
    parser.add_argument("--agent", default="hermes")
    parser.add_argument("--history-chars", type=int, default=4000)
    args = parser.parse_args(argv)
    code, lines = report(args.lessons_file, args.tool, args.gate, args.agent, args.history_chars)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())

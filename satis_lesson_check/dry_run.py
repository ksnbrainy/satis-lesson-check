"""What the lesson check would do with your lesson file, without Hermes and without a model.

    python3 dry_run.py --lessons-file FILE [--tool terminal] [--gate tool] [--checks-per-day 200]
                       [--agent hermes] [--show-block] [--place-sections 2]

Reads the lesson file the way the plugin does and prints counts: how many lessons the check would
carry, which tools would be checked, the size of the question one check would send for a made-up
call, and how many kept lessons a new session would be given with `place: on`. No model call, no
connection, nothing written, and no lesson text printed unless you ask: `--show-block` prints, on
your terminal only, the exact block a new session would be given. Standard library only.
It does not read Hermes's `config.yaml`: the gate, the daily limit and the number of sections
(`place_sections`, for `--show-block`) are the ones given here.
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


def report(
    lessons_file: str,
    tool: str,
    gate: str,
    agent: str,
    history_chars: int,
    checks_per_day: int | None = None,
    given: tuple[str, ...] = (),
) -> tuple[int, list[str]]:
    """`(exit code, lines)`: 0 when a call of `tool` would be checked, 1 when it would not.
    `given` names the settings that came from the command line (`gate`, `checks_per_day`)."""
    core = _core()
    if checks_per_day is None:
        checks_per_day = core.DEFAULT_CHECKS_PER_DAY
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
    lines.append(_config_note(gate, checks_per_day, given))
    lines.extend(place_lines(core, path, agent, headed))
    lessons = core.read_lessons(path, agent=agent)
    lines.append(
        f"The check would carry {len(lessons)} of them "
        f"(kept by you, for agent '{agent}', at most {core.SET_MAX})."
    )
    every_kept = core.read_lessons(path, set_max=len(body) + 1, agent=agent)
    if len(every_kept) > len(lessons):
        if headed:
            steps = sum(1 for lesson in lessons if lesson.get("tool") != [])
            all_steps = sum(1 for lesson in every_kept if lesson.get("tool") != [])
            if not steps:
                about = f"the {len(lessons)} most recently said, all about replies"
            elif steps < all_steps:
                about = f"the {steps} most recently said of the {all_steps} about tool calls"
            else:
                about = f"the {steps} about tool calls first"
            if 0 < steps < len(lessons):
                about += f", then the {len(lessons) - steps} most recently said about replies"
            lines.append(f"{len(every_kept)} kept for this agent; the check carries {len(lessons)}: {about}.")
        else:
            lines.append(
                f"{len(every_kept)} lessons in this plain file; the check carries the "
                f"{len(lessons)} written last."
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
    if never == len(lessons):
        if gate == "all":
            lines.append(
                "No kept lesson is about tool calls; with gate 'all' every call is still checked "
                "against your lessons about replies."
            )
        else:
            lines.append("No kept lesson applies to tool calls: the check will not run.")
            lines.append(
                "Lessons about replies do not open the check; a lesson is about a tool call when it "
                "has `kind: step`, or names a tool and has no `kind`."
            )
    if gate == "all":
        lines.append("Gate 'all': every tool call is checked, one model call each.")
    elif every:
        lines.append(
            "Gate 'tool': because some lesson names no tool, EVERY tool call is checked, one model call each."
        )
    elif never < len(lessons):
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
    if checks_per_day:
        lines.append(
            f"Limits: 3 checks a turn (the default), {checks_per_day:,} a day "
            f"(about {checks_per_day * (len(prompt) // 4):,} tokens a day at most)."
        )
    else:
        lines.append("Limits: 3 checks a turn (the default), no daily limit (0).")
    lines.append(
        f"Result: a call of '{tool}' would be {'CHECKED' if checked else 'run unchecked (gate_skip)'}. "
        "No model call was made and nothing was written."
    )
    return (0 if checked else 1), lines


def place_lines(core: Any, path: Path, agent: str, headed: bool) -> list[str]:
    """What a new session would be given with `place: on`: counts, never a lesson's text."""
    if not headed:
        return [
            "With `place: on`: nothing would be placed. Only a lesson file "
            f"({core.LESSON_FORMAT}) is placed; a plain file is read by the check alone."
        ]
    try:
        text, counts = core.place_block(path, agent)
    except core.PlaceFault:
        return ["With `place: on`: nothing would be placed (the file cannot be read)."]
    if not text:
        return [f"With `place: on`: nothing would be placed (no kept lesson for agent '{agent}' that fits)."]
    lines = [
        f"With `place: on` (off unless you set it), a new session's system prompt would be given "
        f"{counts['lessons']} of the {counts['kept']} lessons kept for agent '{agent}', the most "
        f"recently said first: {counts['chars']:,} characters (roughly {counts['chars'] // 4:,} "
        f"tokens, once a session; the limit is {core.PLACE_MAX:,})."
    ]
    both = None
    if counts["left"]:
        lines.append(
            f"{counts['left']} kept lessons would be left out for room (the least recently said); "
            "the block's last line tells the agent how many."
        )
        try:
            _, both = core.place_blocks(path, agent, sections=2)
        except core.PlaceFault:
            both = None
        lines.append(more_line(core, both, counts["left"]))
    lines.append(sections_line(counts, both))
    if counts["passed_over"]:
        lines.append(
            f"{counts['passed_over']} kept lessons are longer than {core.PLACE_TEXT_MAX} characters "
            "(or name too many tools) and would not be placed."
        )
    if counts["left"]:
        lines.append(
            "--show-block prints that block here (with --place-sections 2, both). "
            "Nothing was placed by this dry run."
        )
    else:
        lines.append("--show-block prints that block here. Nothing was placed by this dry run.")
    return lines


def sections_line(counts: dict[str, int], both: list[dict[str, int]] | None) -> str:
    """One line: how many sections this file needs for every kept lesson that fits to be placed:
    1, 2, or more than two (then how many would still be left out with two)."""
    if not counts["left"]:
        return "Sections this file needs: 1 (one section holds every kept lesson that can be placed)."
    second = " (the second is `place_sections: 2`, off unless you set it)"
    if both is None:
        return "Sections this file needs: more than 1; the file cannot be read now to say more."
    if not both[1]["left"]:
        return f"Sections this file needs: 2{second}."
    return (
        f"Sections this file needs: more than two: {both[1]['left']} lessons would still be left out "
        f"with two{second}."
    )


def more_line(core: Any, both: list[dict[str, int]] | None, left: int) -> str:
    """One line: what `place_sections: 2` would do with the lessons the first block leaves out
    (`both`: `place_blocks`'s counts for two sections; `None` when the file could not be read)."""
    if both is None:
        return "With `place_sections: 2`: the file cannot be read now; nothing to say of a second section."
    still = both[1]["left"]
    if not still:
        said = f"With `place_sections: 2` a second section would place all {left} of them"
    else:
        said = (
            f"With `place_sections: 2` a second section would place {both[1]['lessons']} of them "
            f"and {still} would still be left out"
        )
    return (
        f"{said} ({both[1]['chars']:,} more characters, roughly {both[1]['chars'] // 4:,} tokens a session). "
        f"Two sections use up to {2 * core.PLACE_MAX:,} of the 8,000 characters that all plugins of this "
        "agent share: another plugin with a section of its own may be left out, or push ours out."
    )


def _config_note(gate: str, checks_per_day: int, given: tuple[str, ...]) -> str:
    """One line: the dry run does not read the Hermes config, so say which values it used."""
    limit = f"a daily limit of {checks_per_day}" if checks_per_day else "no daily limit (0)"
    used = (
        f"gate '{gate}' ({'given on the command line' if 'gate' in given else 'the default'}) and "
        f"{limit} ({'given on the command line' if 'checks_per_day' in given else 'the default'})"
    )
    return (
        f"This dry run does not read the Hermes config: it used {used}. If your config.yaml sets "
        "`gate` or `max_checks_per_day` otherwise, pass those values with --gate and --checks-per-day."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--lessons-file", required=True)
    parser.add_argument("--tool", default="terminal", help="the tool of the made-up call (default: terminal)")
    parser.add_argument("--gate", choices=["tool", "all"], help="the `gate` your config sets (default: tool)")
    parser.add_argument(
        "--checks-per-day",
        type=int,
        help=(
            "the `max_checks_per_day` your config sets "
            f"(default: {_core().DEFAULT_CHECKS_PER_DAY}; 0 is no limit)"
        ),
    )
    parser.add_argument(
        "--place-sections",
        type=int,
        choices=[1, 2],
        default=1,
        help="the `place_sections` your config sets, for --show-block (default: 1)",
    )
    parser.add_argument("--agent", default="hermes")
    parser.add_argument("--history-chars", type=int, default=4000)
    parser.add_argument(
        "--show-block",
        action="store_true",
        help="print the exact block a new session would be given with `place: on` (your lessons' text)",
    )
    args = parser.parse_args(argv)
    if args.checks_per_day is not None and args.checks_per_day < 0:
        parser.error("--checks-per-day must be 0 or more")
    given = tuple(key for key in ("gate", "checks_per_day") if getattr(args, key) is not None)
    code, lines = report(
        args.lessons_file,
        args.tool,
        args.gate or "tool",
        args.agent,
        args.history_chars,
        args.checks_per_day,
        given,
    )
    print("\n".join(lines))
    if args.show_block:
        print(_shown_block(args.lessons_file, args.agent, args.place_sections))
    return code


def _shown_block(lessons_file: str, agent: str, sections: int = 1) -> str:
    core = _core()
    try:
        blocks, _ = core.place_blocks(Path(lessons_file).expanduser(), agent, sections=sections)
    except core.PlaceFault:
        blocks = [""]
    text = blocks[0]
    if not text:
        return "\n--show-block: there is no block (nothing would be placed)."
    head = f"--- the block ({len(text):,} characters), between the two lines ---"
    shown = f"\n{head}\n{text}--- end of the block ---"
    if sections == 2:
        more = blocks[1]
        if not more:
            return shown + "\n--show-block: there is no second block (the first holds every lesson it can)."
        head = f"--- the second block ({len(more):,} characters), between the two lines ---"
        shown += f"\n{head}\n{more}--- end of the second block ---"
    return shown


if __name__ == "__main__":
    sys.exit(main())

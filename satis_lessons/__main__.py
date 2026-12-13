"""The lesson file from the command line.

    python -m satis_lessons check FILE
    python -m satis_lessons from-counter --dir COUNTER_FOLDER --agent hermes --out FILE [--group agent]
    python -m satis_lessons block FILE [--agent LABEL] [--max-chars N] [--limit N] [--out LESSONS.md]

`check` prints every problem by line (never the lesson's text) and exits 1 when the file is not
valid. `from-counter` brings a nightly counter's lessons and repeats into FILE (made when it is
not there; never written over when it cannot be read) and prints counts. `block` prints the kept
lessons as one plain block to paste into an agent's instructions.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import store as s


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="satis_lessons", description="The lesson file (satis-lessons/1).")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check")
    check.add_argument("file")
    bring = commands.add_parser("from-counter")
    bring.add_argument("--dir", required=True)
    bring.add_argument("--group", default="agent")  # the counter's own default
    bring.add_argument("--agent", required=True)
    bring.add_argument("--out", required=True)
    block = commands.add_parser("block")
    block.add_argument("file")
    block.add_argument("--agent")
    block.add_argument("--max-chars", type=int)
    block.add_argument("--limit", type=int)
    block.add_argument("--out")
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            try:
                content = Path(args.file).expanduser().read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as exc:
                raise s.LessonsError(f"cannot be read ({type(exc).__name__})") from None
            store, problems = s.check_text(content)
            for problem in problems:
                print(problem)
            if store is None:
                print("not valid")
                return 1
            c = s.counts(store)
            print(
                f"valid {s.FORMAT}: {c['lessons']} lessons ({c['kept']} kept; {c['reply']} reply, "
                f"{c['step']} step), said again {c['said_again']} times, "
                f"learned on {c['agents']} agent{'' if c['agents'] == 1 else 's'}"
            )
            return 0
        if args.command == "from-counter":
            changed = s.bring(args.dir, args.group, args.agent, args.out)
            print(
                f"{changed['added']} lessons added, {changed['said_again']} repeats added, "
                f"{changed['skipped']} left out (no text, no place in the record, or over "
                f"{s.TEXT_MAX} characters); "
                f"the file holds {changed['lessons']} ({changed['kept']} kept)"
            )
            if changed["filled"]:
                print(
                    f"{changed['filled']} of the counter's lessons carry no tool (an older counter); "
                    "it was read from the step each corrected, in the counter's `import/`"
                )
            if n := changed["warnings"]:
                print(f"{n} warning{'' if n == 1 else 's'}: `check` says which lines")
            return 0
        text = s.block(s.read(Path(args.file).expanduser()), args.agent, args.max_chars, args.limit)
        if args.out:
            out = Path(args.out).expanduser().resolve()
            if s._repository_above(out.parent) is not None:
                raise s.LessonsError(
                    "the block holds the person's words: choose a folder outside any repository"
                )
            out.write_text(text, encoding="utf-8")
            out.chmod(0o600)
        else:
            sys.stdout.write(text)
        return 0
    except s.LessonsError as exc:
        print(f"satis_lessons: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

# Satis lessons for Claude Code

Status: **early, for testers; keep it on watch-only.** Tested on made-up hook input, and tried
once in a real Claude Code session (one headless session and one resume, a scratch folder with
its own settings, three made-up lessons, watch-only, no ask command): the two kept lessons
arrived and the retired one did not, the log said `gate_match` for `Bash` and `gate_skip` for
`Read`, no hook error, 0.03 to 0.04 s a hook. Not tried anywhere real: `--ask-command`,
`--mode block`, a long session, a helper agent.

Two commands that read your lesson file (`satis-lessons/1`, the same file the Hermes check and
the counter use) and nothing else of yours:

- **`session-start`** prints your kept lessons for the agent label `claude-code` as one plain
  block; the agent places it at the start of the conversation. Whole lessons only, the most
  recently said first, always under the agent's 10,000-character cap (the last line says how
  many older lessons had no room). Nothing is printed when you have no lesson for this agent.
- **`pre-tool`** gives a planned tool call a second look against the lessons. Watch-only by
  default: it prints nothing and the call goes on; one line goes to its log. With
  `--mode block` a call the second look would replace is stopped once, with the lessons and
  the suggested step as the reason the model sees; the same step taken again runs unchecked.

## What it does not do (read before turning anything on)

- **The second look here sees no history.** The agent writes its session file late, so the
  hook does not read it: the model is shown the planned call and the lessons only. The check
  that was measured on stored sessions saw the end of the history as well. This one is
  unmeasured; every log line carries `"history": false`. Keep it on watch-only until its log
  has been read against what you actually corrected.
- **It asks a model only if you give it a command to ask with** (`--ask-command`): a program
  of yours that reads the prompt on standard input and prints the answer. It is run without a
  shell, inside `--timeout` seconds (default 20), at most `--max-checks-per-turn` times per
  prompt of yours (default 3). The prompt holds your lessons and the planned call's
  arguments: send it only where you would send the session itself. Without `--ask-command`
  (or without `--dir`) nothing is asked; the log only notes that a lesson names the tool.
  Do not use the agent's own headless mode as the ask command until that has been tried: its
  runs may be stored beside your sessions and may start these hooks again.
- **Lessons about replies are placed, never checked.** Most corrections are about a reply,
  not a tool call; `session-start` carries those, `pre-tool` is opened only by a `step`
  lesson (one naming this tool, or none).
- **Every fault lets the call go on**: a missing or damaged lesson file, input that is not
  JSON, an ask command that fails, is slow or prints nothing, a mistyped option, a Python
  older than 3.12. Nothing is printed in any of these cases.

## Settings (one project's `.claude/settings.json`)

Put the hooks into **the `.claude/settings.json` of one project you choose**, not into your user
settings: there they would run in every project on the machine. If that file already has a
`hooks` key, **merge**: add the two entries below to the lists already under `SessionStart` and
`PreToolUse` (or add those two keys beside the ones there). Do not paste over the file, or the
hooks you had are gone. If the project has no such file, this is the whole file:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|clear|compact",
        "hooks": [
          {
            "type": "command",
            "command": "PYTHONPATH=/path/to/satis-lesson-check /path/to/python3.12 -m satis_claude_code session-start --lessons-file /your/folder/lessons.jsonl",
            "timeout": 10
          }
        ]
      }
    ],
    "PreToolUse": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "PYTHONPATH=/path/to/satis-lesson-check /path/to/python3.12 -m satis_claude_code pre-tool --lessons-file /your/folder/lessons.jsonl --dir /your/folder/claude-code-check",
            "timeout": 30
          }
        ]
      }
    ]
  }
}
```

`--dir` is a folder of yours for `checks.jsonl` (time, a code, the tool's name, counts, a
hash of the session id: never a lesson, an argument or a message) and `state.json` (hashes and
counts). Leave `onFailure` unset: the agent's default lets a call go on when a hook fails,
and this hook is built on the same rule.

**To take the hooks out:** delete the two entries from that `settings.json` (or the file, if you
made it for this). They stop with the next session; nothing else was installed. The `--dir`
folder holds only the logs named above and can then go to the Trash. Your lesson file is yours
and is not touched.

**If no block arrives:** a hook started with a Python older than 3.12 does nothing and shows no
error in the session (it writes one line to standard error, which the agent shows only in its
debug view). Run the hook's command by hand, with the same Python, in a terminal:
`echo '{}' | PYTHONPATH=... /path/to/python3.12 -m satis_claude_code session-start --lessons-file ...`
prints the block, or the line that says why not.

## The about file (what you wrote about yourself)

`session-start --about-file /your/folder/about.jsonl` also places what you wrote about
yourself (`satis-about/1`, the page `about-format.md`; you add entries with
`python -m satis_lessons.about add`): after the lessons, in the room they leave
under the agent's 10,000 characters, whole entries only. The lessons keep their room; when none
is left the about block is left out whole. A fault in either file does not cost the session the
other. With `--dir`, the line in `starts.jsonl` gains `about` (entries placed) and `about_left`
(entries left out), and `python -m satis_lessons.about summary FILE --starts .../starts.jsonl`
says at how many session starts the agent was given entries, in the 7 days ending today. That is
"given", not "used". **If Claude Code is the only agent you use, this command is your page:** the
weekly receipt needs a counter folder with a finished night and prints nothing about the file
without one. With one, the receipt prints the same line (`--about-file` and `--starts-log`), but
over its own days, which end yesterday (except on the day the counter first ran): a session you
started today shows there tomorrow, or today with `--until` set to tomorrow's date. The file goes into the
agent's instructions and so to the model provider: read `about-format.md` on what must never be in
it. Tried once in a real scratch session (two made-up entries; the agent quoted both).

## One page for several agents

`session-start` takes `--dir` too (the same folder): it then adds one line a session to
`starts.jsonl` there (the time, how many lessons were placed, how many of them were learned on
another agent; never a lesson). With a counter folder for each agent,

```
python -m satis_counter.agents --agent hermes=~/agent-counter --agent claude-code=~/cc-counter \
    --check-log claude-code=/your/folder/claude-code-check/checks.jsonl --lessons-file /your/folder/lessons.jsonl
```

prints one line an agent with how it was counted, a total only of lines counted the same way,
and what your lesson file says each agent is given. It prints no number for a lesson learned on
one agent and said again on another: each counter knows only its own agent's lessons, so that
repeat is written down as a new lesson. Made-up data only so far.

## What Claude Code cost (for the page's cost line)

```
python -m satis_counter.cost --dir ~/cc-counter --reader claude-code --projects /full/path/to/a/project/folder
```

writes `cost/runs.jsonl` into that counter folder from the usage each answer recorded in the
session files of the folders you name (the same folders as the counter; none by default): token
counts, the model's name and the day, never text or a session's id. With it the page above has
a cost for Claude Code, and a total across agents. Two things to know:

- Helper agents (sub-agents a session started) keep their own files beside the session. They
  are not opened, so the cost is too low by their calls, and the page says by how many files.
  `--helper-usage` opens them for the token counts only.
- A session started by a script (`claude -p` or the SDK) from a plain terminal is marked in its
  file (`entrypoint: sdk-cli`). The nightly counter leaves such sessions out, because their first
  message is a brief and not a person's words, and says how many it left out
  (`--include-scripted` reads them too). The cost keeps them, under the class "scripted"
  beside "session". The files hold no result for a run, so there is no "ended with nothing"
  line. Seen on one real folder (counts only): `sdk-cli` and `claude-desktop` were the values
  there; other `sdk-` values are an assumption. **"Not scripted" means "not started through
  the SDK", nothing more:** a session another program opened in the desktop app
  (`claude-desktop`) counts as a person's. That includes `claude -p` run by anything under the
  desktop app: the app sets the mark for every process it starts (seen on one machine), so
  scripted sessions are under-counted there.

Read on one real folder so far (counts only: no unreadable line). Where helper agents' files are is from Claude Code's documentation
(`<project folder>/<session id>/subagents/agent-<id>.jsonl`, read 2026-12-13); whether an
answer's usage is repeated on each of its lines as assumed is to be settled on a real folder.
Claude Code removes old session files (after 30 days unless set otherwise): run the command at
least that often; lines of sessions whose files are gone are kept.

## The log's codes

`no_lessons`, `gate_skip` (no kept step lesson names this tool), `gate_match` (one does; no
model was asked), `same` (asked; the same kind of step), `moved_observe` (asked; another step;
watch-only), `moved_block` (stopped once), `retry_pass` (the stopped step taken again),
`turn_limit`, `timeout`, `model_error`, `unreadable`, `no_tool`, `internal_error`.

## Open, to settle on a real session

1. Settled by the one real try: a resumed conversation still holds the block placed at its
   start (the agent stores it in the session's file), so the matcher above rightly leaves
   `resume` out. One session, one resume.
2. Whether the block is placed for the agent's helper agents (the pre-tool line says
   `"helper": true` when the call comes from one).
3. What the second look says without history: the share of `moved_observe` among asks, read
   against the counter's corrections for the same days.

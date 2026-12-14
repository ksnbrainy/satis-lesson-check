# The check before a tool call (Hermes Agent): lessons file, settings, cost, failure

The reference page for the Hermes plugin in `satis_lesson_check/`. The short way in is the front
page, [`README.md`](README.md); the counter and the weekly page are on [`counter.md`](counter.md).

## What it needs

- Hermes Agent 0.21.6 or later (a blocking `pre_tool_call` hook and `ctx.llm`; the manifest says
  so as `requires_hermes`). Checked against the harness source as read on 2026-12-12 and
  2026-12-13; not run on 0.21.6 itself.
- Python 3.10 or later (the harness's own). Standard library only; nothing to install.
- A lessons file: one JSON object a line, each with a `text` (the lesson, in a sentence) and optionally
  a `tool` (a tool name or a list of names the lesson is about). For example:

  ```json
  {"text": "Ask before deleting any file outside the project folder."}
  {"text": "Run the tests before saying a change works.", "tool": ["terminal"]}
  ```

  Give each lesson a `tool` where you can: the default gate checks only calls of the tools your lessons
  name. The last 12 lines are used. You can write this file yourself, or let the nightly counter ([`counter.md`](counter.md))
  propose lessons from your corrections into a lesson file (`--lessons-file`); of that file the check
  reads only the lessons you kept. The counter's own working file (`review/...review.lessons.jsonl`) is
  never read as lessons: a model wrote it and nobody has said yes to it.

## What the check can and cannot notice

The check asks a model which step it would take with your lessons beside it, and compares only
**which tool** that step uses with the tool the agent planned. So it notices "a different tool" and
"no tool at all: answer or ask the person first". **It does not compare arguments.** A lesson like
"use `git mv`, not `mv`" can never be flagged when both run in the same tool (a terminal): the
planned call and the better one look the same to it. Lessons that work are of the kind "ask before
you ...", "do not ... without ...", "use the search tool, not the shell, for ...". For "never run
this exact command", a rule-based hook is the better tool.

It looks before a tool call, not at what the agent says, and after `max_checks_per_turn` checks in
one turn (3 by default) the rest of that turn runs unchecked.

## Settings

| Setting | Default | What it does |
|---|---|---|
| `mode` | `off` | `off`: nothing runs. `observe`: check and log, never stop a call. `block`: stop a call the check turned, with a message the agent sees |
| `lessons_file` | none | the lessons file (the counter's, your own lesson file, or one you wrote); none means no check |
| `agent` | `hermes` | with your own lesson file: the label of this agent; lessons scoped to another agent are not used |
| `gate` | `tool` | check only calls of tools a lesson names (a lesson without `tool` always lets the check run); `all`: check every call |
| `history_chars` | 4000 | characters of the session's end the check reads (500 to 20000) |
| `task` | `satis_lesson_check` | the auxiliary slot the check's model call uses |
| `timeout_seconds` | 20 | a check slower than this, the database read included, lets the call run; a value over 25 is read as 25 (the harness's own hook limit is 30 s, and past it the harness blocks the call) |
| `max_checks_per_turn` | 3 | after this many checks in a turn, the rest of the turn runs unchecked |
| `log_file` | `<hermes home>/plugin-data/satis_lesson_check/checks.jsonl` | where the log goes |
| `state_db` | `<hermes home>/state.db` | the session database, opened read-only |

Each can also come from an environment variable `SATIS_LESSON_CHECK_<SETTING>`. To give the check its
own model, set it in the auxiliary slot:

```yaml
auxiliary:
  satis_lesson_check:
    provider: <provider id>
    model: <model id>
```

(or `SATIS_LESSON_CHECK_MODEL`, which also needs your consent to a model override: the harness's
`llm.model_override` capability for this plugin; older harnesses read
`plugins.entries.satis_lesson_check.llm.allow_model_override`. Without it every check is a `model_error`
and the call runs).

## What it sends where

- **One model call per checked tool call**, to the model your profile uses for the check (the auxiliary
  slot above, else your agent's own model), through the harness's own model access. The call holds the
  last 4,000 characters of the session (`history_chars`), your lessons, the planned step, and the
  tools seen in the session: each tool's name with the argument names and value types it was called
  with (not the values).
  Nothing else is sent, and nothing is sent anywhere else: there is no Satis server.
- **It reads** your session database, read-only, and the lessons file.
- **It writes** one log file, and nothing else: never your memory, prompt, settings or sessions. The log
  holds counts and labels only (time, a short hash of the session id, the tool name, the mode, a reason
  code, the number of lessons, the prompt's length, the seconds taken). Never a lesson, an argument or a
  message.

## Cost

Each checked call adds one model call with the default 4,000-character history. With the default tool
gate, the check ran on about 23.5 of every 100 steps of our agent's ordinary work. That rate assumes
every lesson names its tool, as the counter's lessons do; a lesson you write yourself without a `tool`
is checked on every call, which costs about four times as much.

With the default tool gate, at list prices read on 2026-12-12 (no caching), that came to about $0.60
per 100 agent steps with Claude Opus 5.5 as the check's model, and about $0.30 with Claude Sonnet 5.5.

At most 3 checks a turn by default. Your cost depends on your model, your prices and how many of your
calls your lessons are about.

## When it fails

It fails open: on any error, a timeout, an unreadable answer, no database, no history or no lessons,
the call runs and the log says why (`timeout`, `model_error`, `no_lessons`, and so on). A blocked call
that the agent takes again unchanged in the same turn runs without a second check, so a block cannot
loop.

One thing to know: Hermes itself blocks a tool call when a hook raises or runs past
`plugins.hook_callback_timeout` (30 seconds unless you changed it). The check therefore catches every
error inside itself and gives up by its own clock first (`timeout_seconds`, 20 by default, never more
than 25). If you have set the harness's limit below 27, set `timeout_seconds` at least 2 seconds under
it, or a slow model answer would block the call instead of letting it run.


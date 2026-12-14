# satis_lesson_check (Hermes Agent plugin)

Before a tool call runs, a second look at the planned step with the person's standing lessons beside
it. If the second look names another step, `block` mode stops the call and the model sees a short
message: the person's lessons by number, and that it decides what to do instead. The message holds
nothing from the check's answer. The same call taken again unchanged in that turn runs unchecked, so
a block cannot loop; any other call, the one the check had in mind included, is checked as usual.
Off by default.

It is a model's opinion, not a fixed rule: it can miss, and any error lets the call run. For "never
run this command", a rule-based hook is the better tool; this one is for lessons that need reading
("ask before you delete outside the project", "run the tests before you say it works"). The other
half of the add-on, the nightly counter, counts how often you had to say a lesson again.

Needs Hermes Agent 0.21.6 or later (a blocking `pre_tool_call` hook and `ctx.llm`). Standard library
only. Install, the lessons file, what it costs and what was measured: the add-on's README, one
folder up (the repository's front page).

## What it reads, sends and writes

- **Sends:** no connection of its own. One model call for each checked tool call, through Hermes's
  own model access (`ctx.llm`), so it goes to the model provider your profile already uses (or the
  auxiliary slot you set). The call carries the end of the current session (4,000 characters unless
  you change `history_chars`), the planned call cut at 2,000 characters, and at most 12 lessons.
- **Reads outside its own data:** the session database `<hermes home>/state.db`, opened read-only,
  for the current session's messages; and the lessons file whose path you set.
- **Writes:** one log, `<hermes home>/plugin-data/satis_lesson_check/checks.jsonl`: codes, counts,
  sizes and a 12-character hash of the session id. No message text.
- **Does not:** run a shell or another program, keep a background process (one thread a check, for
  the time limit; after a timeout it is left to end by itself), read credentials, send telemetry,
  look for updates, or approve anything. It can only block, and only in `block` mode.

## When it fails, the call runs

Hermes blocks a tool call when a `pre_tool_call` hook raises or runs past
`plugins.hook_callback_timeout` (30 seconds unless you changed it). So the check catches every error
inside itself and ends by its own clock first: the whole check gives up after `timeout_seconds`
(20 by default, never more than 25) and the call runs. **If you set `plugins.hook_callback_timeout`
below 27, set `timeout_seconds` at least 2 seconds under it**; otherwise a slow model answer would
block the call instead of letting it run. With `mode: off` the hook is registered and returns at once:
no file read, no model call, no log.

Files: `plugin.yaml` (the manifest), `__init__.py` (`register(ctx)`: the glue; every harness name is
looked up inside a guarded function), `core.py` (the prompt, the answer, the decision, the read-only
history; no harness imports).

Settings (plugin config, else the environment variable `SATIS_LESSON_CHECK_<NAME>`):

| setting | default | meaning |
|---|---|---|
| `mode` | `off` | `off`, `observe` (check and log, never block) or `block` |
| `lessons_file` | none | a lesson file (`satis-lessons/1`, as the nightly counter's `--lessons-file` keeps it: only the lessons you kept are read), or a plain file you wrote, one `{"text": ...}` a line; the counter's own `review/` files are not read; none means no check |
| `gate` | `tool` | `tool`: check only when a kept lesson names this tool in its optional `tool` field (rows without one always count); `all`: every call |
| `history_chars` | 4000 | characters of the session's end the check carries (500 to 20000) |
| `model` | none | a model for the check, from `SATIS_LESSON_CHECK_MODEL` only (the harness reserves the settings key `model`); needs the operator's consent to a model override (the `llm.model_override` capability; older harnesses: `plugins.entries.satis_lesson_check.llm.allow_model_override`), else every check is a `model_error` and the call runs. Without it: the `auxiliary.satis_lesson_check` slot or the active model |
| `task` | `satis_lesson_check` | the auxiliary task slot |
| `timeout_seconds` | 20 | the whole check, the database read included, gives up (and lets the call run) after this long; a value over 25 is read as 25 |
| `max_checks_per_turn` | 3 | checks in one turn; later calls in that turn run unchecked |
| `log_file` | `<hermes home>/plugin-data/satis_lesson_check/checks.jsonl` | counts, labels and sizes only |
| `state_db` | `<hermes home>/state.db` | the session database, opened read-only |

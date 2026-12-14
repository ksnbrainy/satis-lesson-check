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

Needs Hermes Agent 0.21.6 or later (a blocking `pre_tool_call` hook and `ctx.llm`; by the manifest and the harness's source, not run there). Tested on Hermes Agent 0.23.6: on 2026-12-14 a real tool call was checked in observe mode on a local model, with no capability granted, and the daily limit and the settings listing were tried. Hermes 0.23 refuses a model with a context under 64K for its own agent loop; that is the harness's rule, not the check's, and it matters if you run a small local model.
Standard library only. Install, the lessons file, what it costs and what was measured: the add-on's README, one
folder up (the repository's front page).

## What it reads, sends and writes

- **Sends:** no connection of its own. One model call for each checked tool call, through Hermes's
  own model access (`ctx.llm`), so it goes to the model provider your profile already uses (or the
  auxiliary slot you set). The call carries the end of the current session (4,000 characters unless
  you change `history_chars`), the planned call cut at 2,000 characters, and at most 12 lessons (from a lesson file, lessons
  about tool calls first, then lessons about replies in the places left).
- **Reads outside its own data:** the session database `<hermes home>/state.db`, opened read-only,
  for the current session's messages; and the lessons file whose path you set.
- **Writes:** one log, `<hermes home>/plugin-data/satis_lesson_check/checks.jsonl`: codes, counts,
  sizes, a 12-character hash of the session id and, on a model error, the error's class name. No
  message text.
- **Does not:** run a shell or another program, keep a background process (one thread a check, for
  the time limit; after a timeout it is left to end by itself), read credentials, send telemetry,
  look for updates, or approve anything. It can only block, and only in `block` mode.

## When it fails, the call runs

Hermes blocks a tool call when a `pre_tool_call` hook raises or runs past
`plugins.hook_callback_timeout` (30 seconds unless you changed it). So the check catches every error
inside itself and ends by its own clock first: the whole check gives up after `timeout_seconds`
(20 by default, never more than 25) and the call runs. **If you set `plugins.hook_callback_timeout`
below 27, set `timeout_seconds` at least 2 seconds under it**; otherwise a slow model answer would
block the call instead of letting it run. With `mode: "off"` the hook is registered and returns at once:
no file read, no model call, no log.

## Try it without a model

`python3 dry_run.py --lessons-file FILE --tool terminal` (in this folder) reads your lesson file the
way the plugin does and prints counts: how many lessons the check would carry, which tools would be
checked, and the size of one check's question. No model call, nothing written, no lesson text shown.

## Capabilities (Hermes 0.23 and later)

The plugin declares no capability and needs none: it asks through a task slot it registers itself
(`auxiliary.satis_lesson_check`), which the harness allows a plugin without `llm.task_override`
(that one is for the built-in slots; read in the harness source on 2026-12-14). A line at load
that lists `llm.task_override` among capabilities not granted does not stop the check (seen on 0.23.6, 2026-12-14: the check reached the model with nothing granted). If your harness refuses the slot all the same,
the check asks your agent's active model instead and the log rows say `"task_refused": true`.
Only `SATIS_LESSON_CHECK_MODEL` needs a grant (`llm.model_override`, see the table).

`dry_run.py` needs Python 3.10 or later and says so in one line on an older one (stock macOS `python3` is 3.9).

Files: `plugin.yaml` (the manifest and the settings `hermes plugins config` shows), `dry_run.py`,
`__init__.py` (`register(ctx)`: the glue; every harness name is
looked up inside a guarded function), `core.py` (the prompt, the answer, the decision, the read-only
history; no harness imports).

Settings (plugin config, else the environment variable `SATIS_LESSON_CHECK_<NAME>`):

| setting | default | meaning |
|---|---|---|
| `mode` | `off` | `"off"`, `observe` (check and log, never block) or `block`; in YAML write `"off"` with quotes, the safe spelling |
| `lessons_file` | none | a lesson file (`satis-lessons/1`, as the nightly counter's `--lessons-file` keeps it: only the lessons you kept are read), or a plain file you wrote, one `{"text": ...}` a line; the counter's own `review/` files are not read; none means no check |
| `gate` | `tool` | `tool`: check only when a kept lesson names this tool in its optional `tool` field (rows without one always count); `all`: every call |
| `history_chars` | 4000 | characters of the session's end the check carries (500 to 20000) |
| `model` | none | a model for the check, from `SATIS_LESSON_CHECK_MODEL` only (the harness reserves the settings key `model`); needs your consent to a model override: set `plugins.entries.satis_lesson_check.llm.allow_model_override: true` (the plugin does not declare the `llm.model_override` capability, so there is no consent prompt for it), else every check is a `model_error` and the call runs. Without it: the `auxiliary.satis_lesson_check` slot or the active model |
| `task` | `satis_lesson_check` | the auxiliary task slot |
| `timeout_seconds` | 20 | the whole check, the database read included, gives up (and lets the call run) after this long; a value over 25 is read as 25 |
| `max_checks_per_turn` | 3 | checks in one turn; later calls in that turn run unchecked |
| `max_checks_per_day` | 200 | model calls the check makes in one local day, counted from its own log back to midnight; later calls that day run unchecked (`day_limit`); with a limit set and no log file, no call is checked (`no_log`); when a write to the log fails, the one check under way has already gone out and later calls run unchecked until a write succeeds; two processes on one log can together reach up to about twice the limit; 0 is no limit |
| `log_file` | `<hermes home>/plugin-data/satis_lesson_check/checks.jsonl` | counts, labels and sizes only |
| `state_db` | `<hermes home>/state.db` | the session database, opened read-only |

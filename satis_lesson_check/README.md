# satis_lesson_check (Hermes Agent plugin)

Before a tool call runs, a second look at the planned step with the person's standing lessons beside
it. If the second look names another step, `block` mode stops the call and the model sees a short
message: the lessons, the step the check suggests, and that it may take the original step again if
the lessons do not apply (the retry then runs unchecked). Off by default.

Standard library only. Install, what it sends where, what it costs and what was measured: the
add-on's README, one folder up.

Files: `plugin.yaml` (the manifest), `__init__.py` (`register(ctx)`: the glue; every harness name is
looked up inside a guarded function), `core.py` (the prompt, the answer, the decision, the read-only
history; no harness imports).

Settings (plugin config, else the environment variable `SATIS_LESSON_CHECK_<NAME>`):

| setting | default | meaning |
|---|---|---|
| `mode` | `off` | `off`, `observe` (check and log, never block) or `block` |
| `lessons_file` | none | a `<group>.review.lessons.jsonl` from the nightly counter (`satis_counter`, under its `--dir`/`review/`); none means no check |
| `gate` | `tool` | `tool`: check only when a kept lesson names this tool in its optional `tool` field (rows without one always count); `all`: every call |
| `history_chars` | 4000 | characters of the session's end the check carries (500 to 20000) |
| `model` | none | a model for the check, from `SATIS_LESSON_CHECK_MODEL` only (the harness reserves the settings key `model`); needs the operator's consent to a model override (the `llm.model_override` capability; older harnesses: `plugins.entries.satis_lesson_check.llm.allow_model_override`), else every check is a `model_error` and the call runs. Without it: the `auxiliary.satis_lesson_check` slot or the active model |
| `task` | `satis_lesson_check` | the auxiliary task slot |
| `timeout_seconds` | 20 | the whole check, the database read included, gives up (and lets the call run) after this long |
| `max_checks_per_turn` | 3 | checks in one turn; later calls in that turn run unchecked |
| `log_file` | `<hermes home>/plugin-data/satis_lesson_check/checks.jsonl` | counts, labels and sizes only |
| `state_db` | `<hermes home>/state.db` | the session database, opened read-only |

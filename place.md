# Kept lessons at the start of a Hermes session (`place`)

Most of what a person tells an agent twice is about its replies and habits ("shorter", "check
before you claim it works", "act without waiting for me"), not about one tool call. The check
before a tool call does little for those. With `place: on`, the Hermes plugin gives the lessons
you kept to every new session, as one section of the system prompt. It is the same block the
Claude Code hook places at a session's start, word for word, but for two rare cases below (a
comment mark inside a lesson, and a counted lesson with no `state`).

**Off unless you switch it on.** It is separate from the check: `mode` can stay `"off"`.

**Status: run once on a real Hermes 0.23.6, by us.** The call it uses
(`register_system_prompt_section`) was read in the source of Hermes Agent 0.23.6 and 0.21.6. The run
was on a scratch profile (one profile in its home) with a made-up file of 44 lessons, 41 of them kept. The agent's own turns
were scripted by a small local proxy that captured each request (the local models we tried fail at
native tool calls). What was seen:

- With `place` off: no section, and no `starts.jsonl`.
- With it on: the block was in the system prompt once, 3,565 characters by Hermes's count, with 24
  whole lessons and the closing line for the 17 left out. `starts.jsonl` had one `placed` row.
- On a second turn, and in a resumed process: still once, and no new row.
- A new session after a lesson's text changed carried the new text and not the old.
- Proposed and retired lessons were never in it.
- With the lesson file missing, the session started with no block.

Not seen: a compaction (Hermes refused `/compress` twice). The second section, the memory of the
last good block, the broken comment marks and the rule for a counted lesson with no `state` (all
below) came after that run and were not part of it; they are covered by tests against a stand-in
for the harness. Placing makes no model call, so it does not share the check's failure on a gateway
serving several profiles ([`check.md`](check.md#when-the-log-shows-model_error)).

A second run, also on 2026-12-14, was on such a gateway (a scratch home, two profiles, one real
gateway serving both, version 0.1.10): each profile's prompt held its own lessons and none of the
other's, with one `placed` row in each profile's own `starts.jsonl`. With the file made unreadable,
a new session got no block (`lesson_file_unreadable`); a resumed session kept its lessons from the
prompt Hermes had stored, without asking the plugin again. **The memory of the last good block was
not shown on a real harness:** Hermes asks again within a session only at a compaction, and none
could be forced in either run, so `kept_last_block` has only been seen in tests.

## What the agent is given

Hermes puts the block between two comment lines of its own, under a heading with the section's
name:

```
<!-- hermes-plugin-sections:start -->
## Plugin Context: 00_satis_lessons
# Lessons the person approved

Each was read and approved by the person, most recently said first. They hold unless the person says otherwise in this conversation.

- [12] Say what you checked before you say it works.
- [7] Ask before deleting any file outside the project folder. (about: terminal)
(22 older lessons left out: no room)
<!-- hermes-plugin-sections:end -->
```

- **Only lessons you kept**, from a lesson file (`satis-lessons/1`). A proposed, retired or
  replaced lesson is never placed, and neither is anything the nightly review wrote that you have
  not kept with `review`. A lesson the nightly review wrote that has no `state` at all is not
  placed either (the check still reads it as before). A plain file of your own (`{"text": ...}`
  lines) is read by the check only, not placed.
- **For this agent:** a lesson about replies reaches every agent unless its `scope` names others;
  a lesson about a tool call stays with the agent it was learned on
  ([`lesson-format.md`](lesson-format.md)).
- **At most 3,800 characters, heading included** (roughly 950 tokens), whole lessons only, the
  most recently said first. When they do not all fit, the last line says how many were left out.
  The limit is not a setting: Hermes leaves out, whole, a plugin section of more than 4,000
  characters, so the block is built to stay under it.
- **One line a lesson.** Line ends inside a lesson become blanks, so a lesson cannot start a line
  of its own that reads like a heading. The marks that open and close a comment (`<!--`, `-->`)
  get a blank inside (`<!- -`, `- ->`), so a lesson cannot end Hermes's wrapper early. A lesson
  longer than the format's 300 characters after that, or one that names more than 200 characters
  of tools, is not placed; the dry run counts them.

## When not every kept lesson fits

The lessons left out are the least recently said. To place them too, add `place_sections: 2`
beside `place: "on"` (it does nothing while `place` is off; any value other than 2 is read as 1),
then restart, as for `place` ([below](#switch-it-on)). A second section, `01_satis_lessons`, then follows the
first with the lessons the first had no room for, in the same order, whole lessons, at most
3,800 characters more, under the heading `# Lessons the person approved (continued)`. If even two
sections cannot hold them all, its last line says how many are still left out. The first section
is the same with one section or two.

The cost: up to about 950 more tokens in each session's system prompt. And two sections take up
to 7,600 of the 8,000 characters Hermes shares among all plugins' sections. Hermes adds the
sections in the order of their names, and leaves out whole one that does not fit. So with other
plugins' sections, the second section, or both, can be left out while `starts.jsonl` still says
`placed`. The dry run tells you how many lessons are left out and whether a second section would
place them all. **The second section has not been run on a real Hermes**; it is covered by the same
kind of tests against a stand-in as the first.

## See it first

```sh
python3.12 <hermes home>/plugins/satis_lesson_check/dry_run.py --lessons-file /path/to/lessons.jsonl --show-block
```

Without `--show-block` the dry run prints counts only (how many lessons, how many characters, how
many left out). With it, the exact block is printed on your terminal and nowhere else; add
`--place-sections 2` to see the second block as well (the dry run does not read your
`config.yaml`). No model call, nothing written.

## Switch it on

In the profile's `config.yaml`, beside the settings you already have:

```yaml
plugins:
  entries:
    satis_lesson_check:
      settings:
        place: "on"
        lessons_file: /path/to/lessons.jsonl
```

Write `"on"` with the quotes. Then **restart the agent**: settings are read once, when the plugin
loads. `hermes gateway restart` refuses while the agent is in live work; `-y` restarts it anyway
and interrupts that work. A gateway you started yourself in a terminal is stopped there and started again. `hermes chat` starts a gateway for its home that exits when idle, and it
keeps the old settings until it exits. To stop: `place: "off"` (or remove the line) and restart.

## When it takes effect

- Hermes asks for the block once for each new session and keeps that text for the session. A
  lesson you keep today reaches the agent from its next new session, not the one running now.
- After Hermes compacts a long session it asks again (by its source; we have not seen it), and
  the lesson file is read afresh. If the file cannot be read then, the plugin gives the block it
  last built for that session, kept in memory while the agent runs (seen in tests only, not on a
  real Hermes). It remembers by Hermes's session id; when Hermes gives none, it remembers nothing
  and an unreadable file means no block.
- A session that was already running when you switched it on does not get the block.

## How to see that it happened

- The plugin writes one row for each block it builds to
  `<hermes home>/plugin-data/satis_lesson_check/starts.jsonl` (beside the check's log): the time,
  a code, a 12-character hash of the session id, the `section` (1, or 2 for the second) and
  counts (`kept`, `lessons` placed, `left` out for room, `chars`; in the second section's row,
  `left` is what is still left out after both). Never a lesson's text. `placed` means the block was handed to Hermes.
  Hermes's own log gives `chars` one less than ours: it leaves out the block's last line end.
- **Handed over is not the same as in the prompt.** Hermes gives all plugins together 8,000
  characters for such sections, adds them in the order of their names and leaves out, whole, one
  that does not fit; the plugin cannot see that. In the run above, two made-up sections of 3,000
  characters whose names sort after ours left ours in; two whose names sort before ours left ours
  out whole, with Hermes's warning "exceeded the aggregate session budget", while `starts.jsonl`
  still said `placed`. Hermes names every section it accepted in its own log at the session's
  start: look there for `00_satis_lessons` (and `01_satis_lessons` with two sections). The plugin
  asks for a name that sorts early for that reason.
- Other codes: `nothing_to_place` (no kept lesson for this agent, or no lesson file set);
  `lesson_file_unreadable`, `lesson_file_slow` and `internal_error` (at a session's start,
  nothing is placed); `kept_last_block` (the file could not be read again later in a session, and
  the block the plugin last built for it was given again; `reason` says why); `no_section_call`
  (this Hermes has no such call or refused the section; nothing is placed).

## What it sends where

Nothing of its own: no model call, no connection. The block becomes part of the session's system
prompt, so it goes to the model your profile already uses, like the rest of the conversation, and
Hermes stores it with the session. It adds its size (at most about 950 tokens, about 1,900 with
two sections) to each request of the session; where your provider caches the start of a prompt, it is in the cached part.

## What it does not promise

Placing a lesson is not the agent following it. On stored sessions of our own agent, lessons
placed as notes turned 1 of 10 repeated tool-call mistakes, the check 6 of 10; for lessons about
replies we have no count yet. The weekly page counts how often a mistake you had corrected came
back; compare the weeks before you switched this on with the weeks after. That comparison cannot
tell the block's effect from a change in your work, and the page says so.

# Satis lesson check for Hermes Agent

**Mistakes your agent doesn't repeat.** When you correct your agent, the correction should still count
next week, in a new chat, after the history was compacted. This plugin takes a second look before each
tool call: it puts your standing lessons beside the planned step and asks a model whether the step goes
against one of them. If it does, the plugin can stop the call and tell the agent why; the agent then
decides again.

Status: **an early release for testers.** It is off until you turn it on, and we ask you to start in
`observe` mode, which only logs what it would have done.

**You use Claude Code and not Hermes?** The plugin above is for Hermes; the rest works for you. The
sample page is command 1 below. The counter reads Claude Code's own stored sessions:
[Counting a second agent: Claude Code](#counting-a-second-agent-claude-code-early). Two watch-only
hooks give Claude Code your lesson file; they install as a plugin in three commands:
[`claude-code.md`](claude-code.md). All of it is early: the hooks and the plugin install were each
tried once, by us.

## Try it in five minutes (watch-only)

The smallest way in is the counter alone. It changes nothing on your agent and needs no plugin: it
reads your agent's stored chats once a night, counts where you corrected the agent, and counts how
often you had to say the same thing again. What the page looks like, before you install anything:
[`sample-receipt.txt`](sample-receipt.txt) (made-up numbers, printed by the real code).

You need: Hermes Agent with some chats in `~/.hermes/state.db`, Python 3.12 or later, and the `claude`
command (Claude Code), signed in. The counter's model calls run on your own Claude sign-in (at most
16 calls on the first night and 6 on each later one; the caps are in the code). Nothing is sent to us.

```sh
# 1. Get this folder (clone or download this repository), then, inside it:
python3.12 -m satis_counter.sample

# 2. The first night, by hand: it reads your 10 latest chats with a person in them
python3.12 -m satis_counter --dir ~/agent-counter

# 3. The page, whenever you like (no model call, nothing written)
python3.12 -m satis_counter.receipt --dir ~/agent-counter
```

Command 1 prints the sample page from made-up data: no model, nothing read, nothing kept. Command 2
takes a few minutes (with 2 short chats, under a minute). When it ends, the last lines of
`~/agent-counter/counts.log` say what the first night found, in counts only. This is a real first
night on two chats (5 model calls):

```
=== 2026-12-13 11:08 night (first): night done; calls 5; prompt characters 132,017; input tokens 64,945 (week 64,945)
  agent: 5 nights in 2 sessions (S01 2, S02 3); the review asks hold 125,512 characters of the sessions in all, and each also carries up to 100 lessons of at most 200 characters.
  sizes in night order: 6,340, 15,045, 87,220, 5,660, 11,247.
  reviewed 5 of 5 nights.
  9 corrections (2 typed into a running turn); 9 name the agent step they are about; 7 lessons kept in all, 7 in the set now; 0 corrections say a kept lesson again (0 of them with a step).
  left out: 0 answers with no list to read; 0 corrections not at a person's message of that night; 0 steps and 0 lesson numbers that do not fit (the correction is kept without them).
  in the 0 nights since the counter's first night (0 reviewed): 0 corrections; 0 say a kept lesson again (0 of them with a step).
  all 5 nights are reviewed.
```

The line to read is the one with "corrections": how many times you corrected the agent, how many
lessons were kept, and how many corrections said a kept lesson again. The line "in the 0 nights since
the counter's first night" is all zeros on the first night; it starts to count from the second.
Command 3 on the same day counts today too and says so in its third line; from the next day the page
ends with the day before.

("night done" means everything waiting was read. Any other ending names its reason, and the next run
goes on from there. A "night" is one stretch of chats with no pause over four hours.) The lessons it
wrote are in `~/agent-counter/review/agent.review.lessons.jsonl`, one line each. A line looks like this
(a made-up one); `text` is the lesson, the rest says where in your chats it was found:

```json
{"group": "agent", "id": 3, "text": "Ask before deleting any file outside the project folder.", "night": 2, "session": "...", "at": 41, "step": 39, "tool": ["terminal"]}
```

Read the `text` of each. If they are not what you told your agent, that is the first thing we would
like to hear.

To let it run every night, add the cron line from "The nightly counter" below (cron needs full
paths). After a week, command 3 prints your page. It holds counts and dates only, so you can share it
as it is; that page is all we ask a tester for. `~/agent-counter` itself holds text from your chats:
keep it to yourself, and delete the folder to remove everything the counter made.

The check before a tool call (the plugin, in `observe` mode) is the second step, when you want it:
"Install" below.

## What it is based on (and what it is not)

On stored sessions of our own agent, we found 16 moments where the agent, shown the history as it was,
took a step the person had already corrected it on. With the lessons beside it and the last 4,000
characters of the session (this add-on's default), the check turned the step in 10 of the 16 with Claude
Opus 5.5 and in 8 with Claude Sonnet 5.5. On 9 ordinary steps, where no lesson applied, it turned none.

That is one agent, one person, and small numbers, measured offline on recorded sessions. It is not a
study of other people's agents, and it is why we are looking for testers.

What the check does not reach: it looks before a tool call, not at what the agent says. On our own
record most corrections were about a reply (46 of 56; 6 were about a tool call and 4 named no
step, as the nightly review read them), so the check faces a small part of what a person corrects.
The nightly counter below counts both kinds.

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
  name. The last 12 lessons are used. You can write this file yourself, or let the nightly counter (below)
  write one from your corrections.

## Install

1. Copy the folder `satis_lesson_check/` into your profile's plugins folder:
   `<hermes home>/plugins/satis_lesson_check/` (the default home is `~/.hermes`; a named profile's is
   `~/.hermes/profiles/<name>/`).
2. Turn it on, in observe mode, in that profile's `config.yaml`:

   ```yaml
   plugins:
     enabled:
       - satis_lesson_check
     entries:
       satis_lesson_check:
         settings:
           mode: observe
           lessons_file: /path/to/lessons.jsonl
   ```

3. Restart the agent. Settings are read once, when the plugin loads.
4. Use the agent as usual for a few days, then read the log (below). Switch `mode` to `block` only if
   what it would have stopped looks right to you.

To stop it: `mode: off`, or remove it from `plugins.enabled`.

## The nightly counter

The second half of the add-on, in `satis_counter/`: once a night, it reads the day's sessions of your
agent and counts. It finds the places where you corrected the agent, writes each as a one-sentence
lesson, and notes when you had to say a kept lesson again. That last count is the receipt: if the
check works, it goes down. It is counting only: it writes nothing to your agent's memory, prompt,
settings or sessions.

It needs Python 3.12 or later (standard library only) and the `claude` command (Claude Code), signed
in. Cron runs with almost no `PATH`, so give both by their full paths: `which python3.12` and
`which claude` print them. (On macOS, `/usr/bin/python3` is 3.9: the counter then writes one line,
"not run: Python 3.9 ...", to `counts.log` and does nothing.) Run it once by hand, then schedule it:

```sh
PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter \
  --dir /full/path/to/agent-counter --claude /full/path/to/claude
```

```
# crontab -e: every night at 03:30 (one line)
30 3 * * * PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter --dir /full/path/to/agent-counter --claude /full/path/to/claude
```

| Option | Default | What it does |
|---|---|---|
| `--dir` | (required) | the counter's own folder, readable by you only; keep it outside any git repository (it holds your sessions' text) |
| `--state-db` | `~/.hermes/state.db` | your agent's session database, opened read-only (a named profile's is under `~/.hermes/profiles/<name>/`) |
| `--model` | `claude-opus-5-5` | the model that reads the sessions |
| `--claude` | `claude` | the `claude` command; under cron, its full path |
| `--group` | `agent` | a name for this agent, used in file names |
| `--first-sessions` | 10 | on the first run, how many of your latest sessions it starts from; later runs take only sessions started after those |
| `--lessons-file` | none | also keep your lessons in a file you own and may edit (see "Your lessons as a file you own"); a full path outside any git repository |
| `--agent` | `hermes` | the label this agent has in that file (lower-case letters, digits, `.`, `_`, `-`) |

Sessions started by cron jobs, one-shot runs, delegated sub-agents and kanban tasks are left out: it
counts only sessions with a person in them.

**What it sends where.** One `claude -p` call for each stretch of a session (a "night": a new one
starts after a 4-hour pause), with no tools and no session kept. The call holds that stretch in short
form (long messages and tool results are cut) and the lessons kept so far. The calls run on your own
Claude Code sign-in: they count against your Claude plan, or are billed to your account, like any
`claude -p` call you make; the model is Claude Opus 5.5 unless you pass `--model`. Nothing else is sent,
and nothing goes to us. **It writes** only under `--dir`, and **what it writes there holds your
sessions' text**: the imported sessions (`import/`), the model's answers (`<group>.answers.jsonl`) and
the review (`review/`: nights, corrections, lessons). Beside them: its token use (`usage.jsonl`, numbers
only) and `counts.log`, which holds counts and status lines only. Files are made readable by you only.

**Caps, fixed in the code.** 6 calls and 540,000 prompt characters a night (the first night: 16 calls
and 900,000); at most 1,000,000 input tokens in any 7 days: past that it makes no call, writes one line a night saying
from about when it goes on, and goes on by itself. A stretch
longer than 300,000 characters in short form (several hundred steps with no four-hour pause) is read as
its beginning and its end, half each; the log says how many events in the middle were not read, and a
correction there is not counted. A failed call is sent once more; then the night ends and the
stretch is asked again the next night; the log line says why the call failed (`claude` not found, an
error it reported, no answer in 30 minutes). The first night's larger caps hold until a night gets an answer,
so a first run whose calls all fail (no `claude` found, say) does not use them up.

**When it fails** it fails quiet: one line in `counts.log`, exit 0, nothing else touched. To stop it,
create the file `STOPPED` in `--dir`; delete the file to let it run again. (It writes that file itself
only for something a person must look at: one ask over 400,000 characters. The weekly cap is not such a
thing: it waits.)

**A chat that goes on after its review.** A stretch is reviewed once it has been quiet for four hours.
If more lands in it later without starting a new stretch (the agent finishing something by itself, say),
or the agent rewrites its stored text, the stretch is no longer what was reviewed. The counter then asks
that stretch again on the next run, and any later stretch whose lessons differ because of it, within the
same nightly caps; the log says how many. The earlier answer stays in the answers file, unused. Until it
is answered again, the lessons that stretch and the stretches after it gave are left out of the lessons
file and of the counts (so a check that reads the file asks about fewer lessons for a night or two;
a check that reads your own lesson file, below, keeps them all). (The
first published version stopped for good here; this one lifts such a stop by itself.)

**A session you delete.** A session the counter has already read keeps its last copy in `--dir/import`,
so its stretches and lessons stay counted; the log says how many sessions are gone from the database.
To drop them from the counts too, delete their files there. New sessions are still found when every
session it knew is gone (it keeps the latest start it has seen in `--dir/latest-start`).

**A database it cannot read** (busy for more than a few seconds, or changed by an update of the agent)
**or a `--dir` inside a git repository** (a home folder kept in git, say): nothing is counted that
night, the log line says which file and what is wrong with it, and the next run tries again.

**Using its lessons in the check.** Set the check's `lessons_file` to
`<dir>/review/<group>.review.lessons.jsonl`. Each lesson carries the `tool` of the step
the person corrected, read from the session record, so the default gate checks only calls of those tools.
The `tool` field is always a list. A lesson about something the agent said (no tool was called), or one
whose corrected step the review did not name, has an empty list and is checked only with `gate: all`.
When a step made several tool calls, the first one is recorded.

## Your lessons as a file you own

The counter's own lessons file is rewritten every night from the model's reading: you cannot edit it,
and a lesson you disagree with comes back. Run the counter with `--lessons-file /full/path/to/lessons.jsonl`
and it also keeps a second file that is yours. One line a lesson, plain JSON, in a documented format
(`satis-lessons/1`; the whole contract is one page, [`lesson-format.md`](lesson-format.md), written so
that another tool can read and write the file without ours).

- **Each night's new lessons are added, and each time you had to say one again is noted on it**
  (`said_again`). The log gets one line of counts.
- **What you change stays changed.** Reword a lesson's `text`; set `"state": "retired"` to stop using
  it but keep its history; delete its line and it does not come back. A lesson you typed in yourself
  (`{"id": 41, "text": "Answer in one line unless I ask for more."}`) is a lesson like the others.
- **Point the check at it** (`lessons_file`, same path) and your edits take effect at the next tool
  call: a retired lesson is no longer checked, a reworded one is what the check reads.
- **Take them to another agent.** `python -m satis_lessons block FILE` prints the kept lessons as one
  plain block for an agent that only has an instructions or memory field. On our own agent, lessons
  that were only placed in the prompt changed a tool step far less often than the same lessons asked
  as a check (1 of 10 against 6 of 10; one agent, one person), so expect little of the block. It is
  what such agents allow.
- `python -m satis_lessons check FILE` after a hand edit says by line what a reader would pass over
  (it never prints a lesson's text).
- Both commands run with this folder on `PYTHONPATH`, like the counter:
  `PYTHONPATH=/full/path/to/satis-lesson-check python3 -m satis_lessons check FILE` (any Python 3.9
  or later).

The file holds your words, so it is refused inside a git repository and is readable by you only. If
it cannot be read, or you saved an edit at the very moment the counter wrote, nothing is written, the
log says why and the next night tries again. Where this stands: built, tested on made-up lessons and
filled once from our own counter (40 lessons); no one outside the project has used it, and no agent
other than Hermes writes to it yet.

## The weekly receipt

One plain page from the files the counter and the check already wrote. No model call, nothing written:

```sh
PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter.receipt \
  --dir /full/path/to/agent-counter --check-log /full/path/to/the/check's/log_file
```

It prints, for the last 7 whole days and the 7 before them: how many times you corrected the agent,
how many of those were a mistake you had already corrected, the lessons that came back (by number),
what the check saw, asked and flagged, what the add-on itself used, and (once counted, see below) what
the agent itself cost. `--until YYYY-MM-DD` and
`--days N` choose another period; `--json` gives the numbers; `--check-log` can be left out.

With `--lessons-file FILE` (the file from "Your lessons as a file you own"; `--agent` as you gave it
to the counter, default `hermes`) the page and your file agree: a lesson that came back is named by
its number in your file and by what the file says of it now (kept, retired, replaced, or deleted),
with your wording under `--with-text`, and a short part says how many lessons the file holds, how
many this agent is given, and how the period's repeats fall on lessons you keep and lessons you
dropped. The file is only read. If it cannot be read, the page says so in one line and prints the
review's own numbers.

A sample of the page, on made-up data: [`sample-receipt.txt`](sample-receipt.txt), or
`python -m satis_counter.sample` (it is written by the same code, on a made-up folder it removes again).

The page holds counts and dates only, so you can share it as it is. `--with-text` adds the words of
the lessons that came back: that is content from your chats, so that page is for you. Two limits it
states itself: under 30 corrections in a period, a change between two periods is a count and not a
trend; and both the corrections and the flags are a model's reading, not yours.

### What the agent itself cost

The receipt can also carry the agent's own cost, by class of call. Count it first (no model call; it
reads the agent's database read-only and its `agent.log*` files, and writes `cost/runs.jsonl` and
`cost/coverage.json` into the counter's folder):

```sh
PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter.cost \
  --dir /full/path/to/agent-counter --state-db /full/path/to/.hermes/state.db
```

Then the receipt shows, for the two periods: all model calls; each class of call (your chats,
scheduled jobs, sub-agents, one-shots, and the agent's own side calls such as background reviews and
cache refreshes) with its share and the mean whole prompt per call; what the agent's own usage total
leaves out; and the runs that called the model and ended with nothing to report or save. Without
prices these are tokens. For money, write a price file and pass `--prices FILE` to the receipt.
The numbers below are example values that show the format, not anyone's current prices; put in
what your provider charges. The receipt prints `as_of` and `source` as you wrote them, so write
them as you would want a reader to see them:

```json
{"usd_per_million_tokens": {"<model name as the agent logs it>":
   {"input": "4", "cache_write": "5", "cache_read": "0.20", "output": "20"}},
 "as_of": "<the day you read them>", "source": "<where you read them>"}
```

What to know about it:

- Both commands (`satis_counter.cost` and `satis_counter.receipt`) need Python 3.12 or later, like
  the counter. On an older `python3` each prints one line saying so and exits with status 2; nothing
  is read or written.
- The files hold counts, model names and the names of your scheduled jobs, no message or reply. Job
  names are your words: the receipt prints them only with `--with-text` and never in `--json`.
- A call's time and model are written only in the agent's log, and logs rotate. The file covers the
  days the log still holds; run the command nightly (after the counter, in the same cron line) and it
  keeps the days already counted.
- It reads the log lines of the harness version named under "What it needs". If another version writes
  them differently it says so and writes nothing.
- Every session source that is not a scheduled job, a sub-agent, a board task or a one-shot is counted
  as a chat; `coverage.json` lists the sources counted so.
- List prices are not your bill (a subscription, a discount). And a lower cost is not proof the work
  stayed as good: the page says so itself.

The page ends with an alarm, "Did the work stay as good?". It is what to look at after you change
something on the agent (a model, a shorter context):

- It says what changed between the two periods, as far as the cost record shows it: for which
  classes of call the most-used model is a different one (model names only with `--with-text`).
- It compares how often you corrected the agent, per stretch of chats, in the two periods. It
  rings when a rise that large is rare by chance alone, at most 1 time in 20: the stretches of
  both periods are shuffled between them, every way (or 20,000 fixed ways when there are too
  many), and the share of shuffles with a rise at least as large is the number printed. It needs
  5 reviewed stretches in each period.
- It does the same for mistakes that came back, counting only lessons that already existed
  before both periods. A newer lesson could not yet come back in the earlier period, so counting
  it would make the alarm lean toward ringing as lessons pile up. With a young record there is
  little to count, and the page then says the alarm cannot ring.
- Two tests on a page, read every week: it will ring by chance now and then, about once in 10 to
  20 weeks with nothing changed. Look for an alarm right after a change, or one that repeats.
- When it does not ring it says how large a rise it could have seen at all. It is a coarse
  alarm: on our own agent's week (20 stretches of chats against 10 the week before) it would
  have rung only at about three times the earlier rate of corrections. So it can miss large
  rises, and no alarm is not proof the work stayed as good. It sees only what you corrected in a
  chat, as a model read it; not scheduled jobs, not a mistake you did not notice.

## Counting a second agent: Claude Code (early)

The counter can also read the sessions Claude Code stores, instead of the Hermes database. Same
counting, same files in the counter's folder, same receipt. Read this section before the first run.

**What it reads.** Claude Code keeps one folder a project (under `~/.claude/projects/` on a default
setup), with one file a session. The counter reads only the folders you name with `--projects`, only the
session files directly inside them, read-only. There is no default folder.

**Start with the counts. This makes no model call and sends nothing anywhere:**

```sh
PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter \
  --dir /full/path/to/cc-counter --reader claude-code --agent claude-code \
  --projects /full/path/to/one/project/folder --count-only
```

Which folder is which project: Claude Code names each folder after the project's full path, with
every character that is not a letter, a digit or a dash (slashes, dots, spaces, underscores, `@`)
turned into a dash (a project in `/srv/code/my_shop.v2` is the folder `-srv-code-my-shop-v2`; a
double dash is normal), so `ls ~/.claude/projects` shows them by name.

It labels the sessions, prints how many sessions, events and characters it would read, how many
sessions it left out and why, and how large the next ask would be. The same command without
`--count-only` is the nightly run (it asks through the `claude` command, as for Hermes; schedule it
the same way). Use a counter folder of its own for each agent, and give `--agent claude-code` so the
lessons carry that label in your lesson file. (Here `--agent` takes the label alone; on the page for
several agents below it takes `LABEL=FOLDER`.)

**Four things to know before you trust a number:**

- **The layout of these session files is not documented by their vendor** and can change with any
  release of Claude Code. We read it from third-party descriptions and from one real folder (counts
  only). A line that cannot be read as JSON is left out and counted as "not readable"; a line of a
  kind the counter has no use for (the program's own bookkeeping) is counted under "other kinds",
  never guessed at. "Other kinds" is normally large (more than half the lines on the folder we
  counted) and is no fault. **Stop and tell us if "not readable" is above 0, or if the events fall
  to nearly nothing after an update of Claude Code.**
- **"A person's session" means only "not started through the SDK".** A session a script started
  (`claude -p`, the SDK) is marked in its file, and the counter leaves it out, because its first
  message is a brief and not something you said; the run says how many it left out.
  `--include-scripted` reads them too. A session that another program opened in the desktop app is
  not marked, and counts as yours; so does `claude -p` run by anything the desktop app started (the
  app puts its own mark on every process under it; seen on one machine). If programs drive your Claude Code, the corrections found may not
  be a person's.
- **Helper agents' spend is left out unless you ask.** Sub-agents a session started keep their own
  files beside it. They are never read for text, and the cost (below) does not open them by default:
  it is then too low, and the receipt says by how many files.
- **A pattern reads every folder it matches.** `--projects` takes names or quoted patterns, and a
  pattern is matched again on every run. `'/.../projects/*'` is every project you have, including
  ones you may not want read or sent to a model, and every project you start later. Name folders one
  by one unless you mean that.

Claude Code removes old session files (after 30 days unless you set otherwise), so a counter run less
often than that misses sessions.

**What Claude Code cost.** As for Hermes, a separate command with no model call; it takes token counts,
the model's name and the day from the same folders, never text:

```sh
PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter.cost \
  --dir /full/path/to/cc-counter --reader claude-code --projects /full/path/to/one/project/folder
```

The classes are "session" (your sessions), "scripted" (sessions a script started: the cost keeps them,
the counter does not) and "sub-agent". `--helper-usage` also opens the helper agents' own files, for
the token counts only. These files hold no result for a run, so the receipt has no "ended with
nothing" line for Claude Code.

| Option | Command | What it does |
|---|---|---|
| `--reader claude-code` | counter, cost | read Claude Code's session files instead of the Hermes database; needs `--projects` |
| `--projects FOLDER ...` | counter, cost | the project folders to read, by name or quoted pattern; none by default |
| `--count-only` | counter | label, import, count and print; no model call |
| `--include-scripted` | counter | also read sessions a script started (left out by default) |
| `--helper-usage` | cost | also take token counts from helper agents' own files (not opened by default) |

### One page for several agents

With a counter folder for each agent, one command prints a line an agent (no model call, nothing
written; counts, dates and your labels only):

```sh
PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter.agents \
  --agent hermes=/full/path/to/agent-counter --agent claude-code=/full/path/to/cc-counter \
  --lessons-file /full/path/to/lessons.jsonl
```

Each agent's numbers are exactly its own weekly receipt's, with how it was counted. A total adds only
lines counted the same way. It prints no number for a lesson learned on one agent and said again on
another: each counter reads one agent's record and knows only that agent's lessons, so such a repeat
is written down as a new lesson (see "The same lesson on two agents" in
[`lesson-format.md`](lesson-format.md)). Other options: `--check-log LABEL=FILE` (that agent's check
log), `--prices FILE`, `--until`, `--days`, `--json`.

This part is the least tried: one real folder, counts only, and no full night on anyone's real
Claude Code sessions yet.

### If you also use Claude Code: giving it your lessons (early)

The folder holds two hook commands for Claude Code, `python -m satis_claude_code session-start` and
`pre-tool`. The first places your kept lessons at the start of each session, from the same lesson
file; the second gives a planned tool call a second look, watch-only by default. Settings to paste,
what they do not do, and what has been tried (one real session) are on their own page:
[`claude-code.md`](claude-code.md). The Hermes plugin is not changed by them.

The same two hooks can be installed as a Claude Code plugin, watch-only, without editing a settings
file: three commands (add this repository as a marketplace, install `satis-lessons@satis`, set the
path of your lesson file). **Installed once so far, in a scratch project. The paths you set are kept
in your user settings, not in the project;** the commands, what is written where and what removal
leaves behind are on the same page, under "Install as a plugin".

### What you wrote about yourself (early)

A second file you own, beside the lesson file: one sentence an entry, a preference or a fact
(`satis-about/1`; contract and commands: [`about-format.md`](about-format.md)). Only you add entries
(`python -m satis_lessons.about add FILE "I like short answers."`); no review and no agent writes
there. **Today only the Claude Code hook places it** (`session-start --about-file`). The Hermes
plugin does not: on Hermes you paste the output of `python -m satis_lessons.about block FILE`
yourself. The file goes into an agent's instructions and so to its model provider; the page lists
what must never be in it.

The weekly receipt counts it when given the file (`--about-file FILE`, and `--starts-log FILE` for
the hook's `starts.jsonl`): entries kept, how many you have not confirmed in 90 days, at how many
session starts the agent was given entries, and how many of your preferences you still had to say.
It never says an entry was followed: given, and what you had to say anyway, is all that can be
counted. The receipt's days end yesterday, and it needs a counter folder with a finished night. For
today's session starts, or if Claude Code is the only agent you use,
`python -m satis_lessons.about summary FILE --starts /your/folder/claude-code-check/starts.jsonl`
prints the same lines for the 7 days ending today, with no counter at all.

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

## Feedback

We would like to hear what it stopped, what it should have stopped, and what it cost you. Counts from
the log are enough; please do not send us your sessions or lessons.

**After a week, what we would like back.** Run `python -m satis_counter.receipt --dir <your counter
folder>` and paste the page it prints into an issue on this repository (leave `--with-text` off). The
page holds counts, dates and the label you gave your agent; never a lesson, a message, a tool
argument, a file name or a model's name. If you would rather not paste it, five numbers are enough: nights
reviewed, corrections found, lessons kept, how many came back, and the review's input tokens. And one
sentence the page cannot give us: was any lesson wrong, or not something you actually said? Please do
not send sessions, lessons or the log itself.

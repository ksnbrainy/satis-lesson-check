# The nightly counter, your lesson file and the weekly receipt

The reference page for the counting half of the add-on. The short way in is the front page,
[`README.md`](README.md); the check before a tool call is on [`check.md`](check.md).

Contents: [The nightly counter](#the-nightly-counter) ·
[Your lessons as a file you own](#your-lessons-as-a-file-you-own) ·
[The weekly receipt](#the-weekly-receipt) ·
[What the agent itself cost](#what-the-agent-itself-cost) ·
[Counting a second agent: Claude Code](#counting-a-second-agent-claude-code-early) ·
[One page for several agents](#one-page-for-several-agents) ·
[What you wrote about yourself](#what-you-wrote-about-yourself-early)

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
| `--ask-command` | none | ask through a command of your own instead of `claude`, a model on your own machine for one (see "Asking a model of your own") |
| `--body-max` | 300,000 | the most characters of one working stretch that an ask holds; a longer one is read as its beginning and its end. Lower it for a model with a small context window |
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

**Using its lessons in the check.** Run the counter with `--lessons-file` (next section), keep the
lessons you agree with (`python -m satis_lessons review FILE`), and set the check's `lessons_file` to
that file. The check does not read the counter's own `review/` files. Each lesson carries the `tool` of the step
the person corrected, read from the session record, so the default gate checks only calls of those tools.
The `tool` field is always a list. A lesson about something the agent said (no tool was called), or one
whose corrected step the review did not name, has an empty list and is checked only with `gate: all`.
When a step made several tool calls, the first one is recorded.

### Asking a model of your own (early)

By default the review is asked through the `claude` command, so the short form of your chats goes
wherever that command sends it. If your agent runs on a model on your own machine and you want the
review to stay there too, give the counter a command to ask with:

```sh
PYTHONPATH=/full/path/to/satis-lesson-check /full/path/to/python3.12 -m satis_counter \
  --dir /full/path/to/agent-counter --ask-command "/full/path/to/your-model-command ARGS" --body-max 30000
```

- **What the command gets and gives.** The question arrives on its standard input (two fixed
  sentences of instruction, then the stretch of chat and the lessons so far); whatever it prints on
  standard output is taken as the answer. It is split into words here and run without a shell, in an
  empty folder: `~`, `$VARS` and pipes do not work, so give full paths. Exit code other than 0, no
  output, or no answer in 30 minutes: the stretch is asked again the next night, and `counts.log`
  says which of these it was. With `--ask-command`, `claude` is never run and `--model` and
  `--claude` are not used.
- **Any program that reads a prompt on standard input and prints the answer fits**: the command-line
  tool of a local model runner, or a five-line script of yours that posts to a local endpoint. We
  name none because we have tried none. Give it no tools.
- **Mind the context window.** One ask holds up to 300,000 characters of chat by default, more than
  most local set-ups take. Set `--body-max` to what yours holds, counting about 2 characters a token
  and leaving room for the lessons and the answer (a window of 32,000 tokens: `--body-max 30000`).
  Some runners cut a long input without saying so; the model then answers on a part of it only.
  `--count-only` prints the size of the next ask and makes no call.
- **The caps still hold** (16 asks on the first night, 6 on later ones). Your command reports no
  token counts, so the weekly cap of 1,000,000 input tokens is counted from the characters sent
  (1.8 a token), and `usage.jsonl` marks those lines `"est": true`.
- **Not measured, and it matters.** Every number on these pages comes from reviews read by Claude
  Opus 5.5. How well a smaller model finds your corrections we do not know: expect it to miss some
  and to propose some you never said. What protects you is the same as always: a lesson the review
  writes is only *proposed*; nothing reaches an agent until you keep it in `review`. If you try this,
  how many proposed lessons you kept and dropped is the most useful thing you can tell us.

## Your lessons as a file you own

The counter's own lessons file is rewritten every night from the model's reading: you cannot edit it,
and a lesson you disagree with comes back. Run the counter with `--lessons-file /full/path/to/lessons.jsonl`
and it also keeps a second file that is yours. One line a lesson, plain JSON, in a documented format
(`satis-lessons/1`; the whole contract is one page, [`lesson-format.md`](lesson-format.md), written so
that another tool can read and write the file without ours).

- **Each night's new lessons are added as `proposed`, and each time you had to say one again is noted
  on it** (`said_again`). The log gets one line of counts.
- **You say which are yours.** `python -m satis_lessons review FILE --dir <the counter's folder>` shows
  each proposed lesson, how often you said it and your own message it was read from, and asks keep or
  drop (`--list` only shows them; `--keep 3 5 --drop 4` asks nothing; `--sheet` prints them for
  your own agent to ask you once, see [`lesson-format.md`](lesson-format.md)). Kept: `"state": "kept"`.
  When you run the counter by hand and 3 or more lessons wait (or one was proposed over 14 days ago),
  its lines end with one sentence naming the `--sheet` command, at most once in 7 days; the log
  gets the line `lessons: the sheet was suggested` (no text) so it can tell. Run from cron, it prints nothing.
  Dropped: `"state": "retired"`, and it is not proposed again. Until then no agent is given it. A
  file written by a version before 0.1.3 had the counter's lessons as kept with nobody's yes: they are
  not given either, and the next run sets them back to proposed and says so.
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
- It reads the log lines of the harness version named under "What it needs" on [`check.md`](check.md). If another version writes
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
- **A run nobody watched has no corrections to count.** The counter looks for what a person told
  the agent; in a session where the only thing you typed is the first request, it finds nothing,
  by design. Lines the program itself puts where your messages go (the word that a background
  command ended, a reminder, a command's output, the mark of an interruption) are passed over
  when the whole message is one or more of them and nothing else, so they are not read as you
  speaking; a sentence of yours beside or between them is kept whole. On three real folders
  (counts only) 156 messages were wholly such a line and 5 of them carried the program's own
  mark, so the mark alone would not find them. The list is not complete: the lines a slash
  command leaves are still read as yours.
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

# Security

## Reporting a vulnerability, privately

Please do not open a public issue for a vulnerability. Use GitHub's private vulnerability reporting
on this repository: the **Security** tab, then **Report a vulnerability**. Only the maintainers see
the report. Say what you did, what happened and what you expected; made-up data is enough, and
please do not send your own sessions, lessons or logs.

We answer as soon as we can; this is an early release kept by a small project, and there is no paid
bounty. A fix is published here with a note in the release that names the reporter if they wish.

## In scope

Anything in this repository that lets text or a person other than the owner of the machine change
what the agent is told or allowed to do, or that moves the owner's text somewhere it should not go.
For example:

- text inside a chat, a tool's output or a file (not typed by the person as a correction) that
  ends up given to an agent as a lesson, or as "what you wrote about yourself", without the
  person's yes;
- a model's answer that is shown to the agent as if the person had said it, or that lets a tool
  call run without the check it should have had;
- a lesson, a message, a tool argument or a path written to a log, the weekly page or anything
  else this add-on says holds counts only;
- anything sent over the network other than the model calls the pages describe (the check's call
  through Hermes, the nightly review through your own `claude` command, and the commands you give
  with `--ask-command`);
- a file written outside the folders you named, a file written readable by other users, or a
  lesson file or settings file written over without being read first;
- a hook or the check failing closed (stopping the agent) where the pages say it fails open, or a
  block that can loop.

## Not in scope

- The check missing a mistake, or flagging a step that was fine: it is one model's opinion of one
  step, and the pages say so. We would still like to hear about it, in an ordinary issue, with
  counts only.
- What the model you chose does with the text it is sent, and how the endpoint your own `claude`
  command or Hermes profile is configured for handles it.
- Someone who can already write to your lesson file, your settings or this folder: they can
  change what the agent is told by design. Your lesson file and about file are written with
  mode 600.
- Hermes Agent and Claude Code themselves: report those to their own projects.

## What to know before you rely on it

- The nightly review is a model reading your chats. What it finds is only proposed; nothing it
  wrote is checked or placed until you keep it (`python -m satis_lessons review FILE`).
- Runs on macOS and Linux. Windows is not supported.
- Everything is watch-only until you change a setting. `block` mode can stop a tool call; read
  "When it fails" on `check.md` first.

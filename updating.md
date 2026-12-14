# Updating the Satis lesson check

Your data stays where it is: the counter's folder, your lesson file, both logs and your settings
are outside everything an update replaces. The short form is on the [front page](README.md#updating-it).

## This folder (the counter, `review`, the receipt)

`git pull` in your clone (or download it again). The counter and `review` run from this folder, so
they are new from the next run; a cron line that names this folder needs no change.

## The Hermes plugin

It is a copy. Remove the installed folder first, then copy the new one from this folder, then
restart the agent:

```sh
rm -rf <hermes home>/plugins/satis_lesson_check
cp -R satis_lesson_check <hermes home>/plugins/satis_lesson_check
```

Copying over the old folder would leave behind files a newer version deleted, and the old
`__pycache__`. Nothing of yours is in that folder: the settings are in the profile's `config.yaml`,
the log is in `<hermes home>/plugin-data/satis_lesson_check/`, and the lesson file is where you put
it. (If you pointed `log_file` or `lessons_file` into the plugin folder yourself, move that file out
first.) The copy's `plugin.yaml` says what is installed (now `version: "0.1.8"`).

What changed, newest first:

- **From before 0.1.8:** the check carried the 12 lessons most recently said whatever their kind,
  so in a file with many lessons about replies the lessons about tool calls could be pushed out
  and the check never ran. Now lessons about tool calls take the places first. Run the dry run
  (front page, "The check before a tool call", step 2) to see what yours carries.
- **From before 0.1.6:** there is now a limit of 200 checks a day ([`check.md`](check.md#settings)).
- **From before 0.1.3:** only lessons you kept are read, so `review` your file once (the counter
  prints the line) or the check has nothing to use.

## The Claude Code plugin

```sh
claude plugin marketplace update satis
claude plugin update satis-lessons@satis --scope local
```

Then start a new session. If the second command says "already at the latest version" and
`claude plugin list` shows less than 0.1.4, uninstall and install again, then run the install's
`claude plugin configure` line again (the third of the three commands near the top of the front
page, also in [`claude-code.md`](claude-code.md#install-as-a-plugin-the-short-way-watch-only)): the
install asks for nothing and only prints that the options are not set.

Tried by us only from a local marketplace folder (0.1.2 to 0.1.3, 2026-12-14: the update worked and
the lesson-file setting survived); not yet from the marketplace as hosted on GitHub.

- **From before 0.1.4:** its tool-call note reads the lessons in the same order as the Hermes
  check, lessons about tool calls first.

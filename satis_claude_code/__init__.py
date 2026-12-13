"""Satis lessons for Claude Code: two hook commands. Their page: `claude-code.md` in the add-on's
folder (in the source repository, `README.md` beside this package).

`session-start` places the person's kept lessons at the start of a conversation; `pre-tool` gives a
planned tool call a second look against them. Both read the lesson file (`satis-lessons/1`) and reuse
the lesson check's own code (`satis_lesson_check.core`, `satis_lessons`); nothing is decided here that
is decided there. Standard library only.
"""

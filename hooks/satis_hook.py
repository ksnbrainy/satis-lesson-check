"""Start one of the two Satis hooks from the Claude Code plugin. Written for any Python 3.

    python3 satis_hook.py session-start | pre-tool

The plugin's settings arrive in the environment (`CLAUDE_PLUGIN_OPTION_LESSONS_FILE`,
`..._ABOUT_FILE`, `..._PYTHON`), with the plugin's own folder (`CLAUDE_PLUGIN_ROOT`) and a folder for
its two logs (`CLAUDE_PLUGIN_DATA`). The hooks need Python 3.12 or later: started by an older one,
this file starts itself again, once, with the Python you named or the first of `python3.14`,
`python3.13`, `python3.12` on the PATH. Watch-only, always: no `--mode`, no ask command. For those,
use the settings on the page `claude-code.md` instead of the plugin.

Every fault ends with exit 0 and no lesson placed, so the session goes on; one line on standard
error says why (the agent shows it only in its debug view). A lesson file that cannot be read is
also said in the session itself, as the hook's `systemMessage`.
"""

import os
import shutil
import sys

AGAIN = "SATIS_HOOK_STARTED_AGAIN"
NEWER = ("python3.14", "python3.13", "python3.12")


def say(text):
    sys.stderr.write("satis-lessons: nothing done: " + text + "\n")


def option(name):
    return os.environ.get("CLAUDE_PLUGIN_OPTION_" + name, "").strip()


def newer_python():
    named = option("PYTHON")
    if named:
        return named if os.path.isfile(named) else None
    for name in NEWER:
        found = shutil.which(name)
        if found:
            return found
    return None


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    if command not in ("session-start", "pre-tool"):
        say("the first argument is session-start or pre-tool")
        return 0
    if sys.version_info < (3, 12):  # noqa: UP036 - the point of this file
        target = None if os.environ.get(AGAIN) else newer_python()
        if not target:
            say(
                f"Python {sys.version_info[0]}.{sys.version_info[1]}; the hooks need 3.12 or later "
                "(set the plugin's option 'Python 3.12 or later' to its full path)"
            )
            return 0
        os.environ[AGAIN] = "1"
        try:
            os.execv(target, [target, os.path.abspath(__file__), command])  # noqa: S606 - no shell, on purpose
        except OSError:
            say("the newer Python could not be started (is the path in the plugin's option a program?)")
            return 0
    lessons, about = option("LESSONS_FILE"), option("ABOUT_FILE")
    data = os.environ.get("CLAUDE_PLUGIN_DATA", "")
    if command == "pre-tool" and not lessons:
        return 0
    if not (lessons or about):
        say("no lesson file is set in the plugin's options")
        return 0
    arguments = [command]
    if lessons:
        arguments += ["--lessons-file", lessons]
    if about and command == "session-start":
        arguments += ["--about-file", about]
    if data:
        arguments += ["--dir", data]
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    root = os.environ.get("CLAUDE_PLUGIN_ROOT") or here
    sys.path.insert(0, root)
    from satis_claude_code.hooks import main as run

    return run(arguments)


if __name__ == "__main__":
    try:
        code = main()
    except KeyboardInterrupt:
        raise
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else 0
    except BaseException:  # a hook of ours never stops the agent
        code = 0
    sys.exit(code)

import sys

if sys.version_info < (3, 12):  # noqa: UP036 - the point of this file
    # Written for any Python 3: a hook started with an old `python3` does nothing and lets the
    # agent go on (the rest needs 3.12 or later; give its full path in the hook's command). One
    # line on standard error says why; with exit 0 the agent shows it only in its debug view.
    sys.stderr.write(
        "satis_claude_code: nothing done: Python %d.%d; the hooks need 3.12 or later "  # noqa: UP031
        "(give its full path in the hook's command)\n" % sys.version_info[:2]
    )
    sys.exit(0)

try:
    from .hooks import main

    code = main()
except KeyboardInterrupt:
    raise
except BaseException:  # a hook of ours never stops the agent
    code = 0
sys.exit(code)

"""The lesson file (`satis-lessons/1`): read it, check it, fill it from a counter, print the block.

One plain file a person owns: line 1 names the format, every further line is one lesson.
The contract is the page `lesson-format.md`. Standard library only.
"""

from .store import (
    FORMAT,
    LessonsError,
    Problem,
    Store,
    block,
    bring,
    check_text,
    from_counter,
    read,
    select,
    write,
)

__all__ = [
    "FORMAT",
    "LessonsError",
    "Problem",
    "Store",
    "block",
    "bring",
    "check_text",
    "from_counter",
    "read",
    "select",
    "write",
]

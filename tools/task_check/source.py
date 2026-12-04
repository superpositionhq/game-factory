"""A `source_absent` check (Lab game grader 1.51.0): no line a side added to the game's text files, from the task's
start, matches the check's pattern (a regular expression, read one line at a time). Only lines a side added are read,
so the start always passes and a game that had such a line before the task is never caught; the probe plugin and the
engine's and the checker's own folders are left out. The Lab reads the same lines from the run's change and says the
same words (game_grader.grade.source_absent)."""

import difflib
import fnmatch
import os
import re
from pathlib import Path

# the Unreal text files whose lines are read (the Lab's Unreal grader's TEXT_FILES); a Blueprint is binary, so code a
# Blueprint holds is never read here
TEXT_FILES = ("*.cpp", "*.h", "*.cs", "*.ini", "*.py", "*.json", "*.md", "*.csv", "*.usf", "*.ush", "*.hlsl")
SKIP = {"Binaries", "Intermediate", "Saved", "DerivedDataCache", ".git", ".vs"}  # never the game's change
PROBE = ("Plugins", "TaskProbe")  # the checker's own plugin in a scratch copy
HITS = 3  # matching lines named in the detail
FILE_BYTES = 4 * 1024 * 1024  # a larger file is not read as text, as the Lab's folder grader reads one


def text_files(root):
    """{path relative to `root` (posix): its full path} of the text files a side's change is read from."""
    root, found = Path(root), {}
    for here, dirs, files in os.walk(root):
        rel = Path(here).relative_to(root)
        dirs[:] = [d for d in dirs if d not in SKIP and (rel / d).parts[:2] != PROBE]
        for name in files:
            if any(fnmatch.fnmatchcase(name, g) for g in TEXT_FILES):
                found[(rel / name).as_posix()] = Path(here) / name
    return found


def _lines(path):
    if path is None or path.is_symlink() or path.stat().st_size > FILE_BYTES:
        return []
    data = path.read_bytes()
    if b"\0" in data:
        return []
    return data.decode("utf-8", "replace").splitlines()


_AS_MADE = {}  # a copy's resolved folder -> {path: lines} of its text files as the game made them (remember)


def remember(folder):
    """Keep `folder`'s text files as they are now, before the checker adds its probe to it (seeds.add_probe calls this
    first): what a source_absent check reads of that copy. A copy the checker made from a commit is the commit exactly
    then, and a task try's workspace is what the agent left; nothing the checker, the engine's import or a build writes
    into the copy afterwards (the probe's own settings, a saved-data folder name that differs from copy to copy) is
    read as a line the game added."""
    key = str(Path(folder).resolve())
    if key in _AS_MADE and Path(folder, *PROBE).exists():
        return  # its probe is in already (added twice): what was remembered first is the game's
    _AS_MADE[key] = {path: _lines(full) for path, full in text_files(folder).items()}


def as_made(folder):
    """{path: lines} of `folder`'s text files as remembered before its probe went in, else as they are now."""
    kept = _AS_MADE.get(str(Path(folder).resolve()))
    return kept if kept is not None else {path: _lines(full) for path, full in text_files(folder).items()}


def added_lines(start, side):
    """[(path, line)] of every line `side` (a project folder) adds to a text file of `start`'s, in path order, both
    read as they were before the checker added its probe (as_made)."""
    if Path(start).resolve() == Path(side).resolve():
        return []
    before, after = as_made(start), as_made(side)
    found = []
    for path in sorted(after):
        old, new = before.get(path, []), after[path]
        if old == new:
            continue
        for line in difflib.unified_diff(old, new, lineterm="", n=0):
            if line.startswith("+") and not line.startswith("+++"):
                found.append((path, line[1:]))
    return found


def check(pattern, start, side):
    """(passed, detail) of a source_absent check of `side` against the task's `start` (project folders)."""
    hits = [(path, line) for path, line in added_lines(start, side) if re.search(pattern, line)]
    if not hits:
        return True, "no added line matches"
    named = "; ".join(f"{path}: {line.strip()[:120]}" for path, line in hits[:HITS])
    return False, f"{len(hits)} added line(s) match: {named}"

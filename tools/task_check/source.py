"""A `source_absent` check (Lab game grader 1.51.0): no line a side added to the game's text files, from the task's
start, matches the check's pattern (a regular expression, read one line at a time). Only lines a side added are read,
so the start always passes and a game that had such a line before the task is never caught; the probe plugin and the
engine's and the checker's own folders are left out. The Lab reads the same lines from the run's change and says the
same words (game_grader.grade.source_absent)."""

import difflib
import fnmatch
import os
import re
import subprocess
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


_AS_MADE = {}  # a task try's workspace (its resolved folder) -> {path: lines} of its text files before its probe


class Unrecorded(RuntimeError):
    """A side's text files can't be read as the game made them: no commit names them and no record of them was kept
    before the probe went in. Never read from the folder as it is now: the probe's own lines would read as the game's."""


def _wanted(path):
    parts = path.split("/")
    return (any(fnmatch.fnmatchcase(parts[-1], g) for g in TEXT_FILES)
            and not any(p in SKIP for p in parts[:-1]) and tuple(parts[:2]) != PROBE)


def _split(data):
    if data is None or len(data) > FILE_BYTES or b"\0" in data:
        return []
    return data.decode("utf-8", "replace").splitlines()


def committed(repo, commit):
    """{path: lines} of the text files of `commit` in `repo`, read from git's objects: a side that is a commit, as
    committed, whatever any copy of it holds now."""
    listing = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "-z", "-l", "--full-tree", commit],
                             capture_output=True, check=True).stdout.split(b"\0")
    blobs = {}
    for entry in listing:
        if not entry:
            continue
        meta, path = entry.split(b"\t", 1)
        mode, kind, sha, size = meta.split()
        path = path.decode("utf-8", "replace")
        if kind == b"blob" and mode != b"120000" and _wanted(path):
            blobs[path] = (sha.decode(), int(size) if size != b"-" else 0)
    found = {}
    wanted = [(path, sha) for path, (sha, size) in sorted(blobs.items()) if size <= FILE_BYTES]
    found.update({path: [] for path, (_, size) in blobs.items() if size > FILE_BYTES})
    if wanted:
        out = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], check=True, capture_output=True,
                             input="".join(f"{sha}\n" for _, sha in wanted).encode()).stdout
        at = 0
        for path, _ in wanted:
            header_end = out.index(b"\n", at)
            size = int(out[at:header_end].split()[2])
            found[path] = _split(out[header_end + 1:header_end + 1 + size])
            at = header_end + 1 + size + 1
    return found


def remember(folder):
    """Keep a task try's workspace's text files as the agent left them, before the checker adds its probe to it
    (seeds.add_probe calls this first): what a source_absent check reads of that side (remembered). A copy made from a
    commit is read from the commit itself (committed), never from this record or the copy."""
    key = str(Path(folder).resolve())
    if key in _AS_MADE and Path(folder, *PROBE).exists():
        return  # its probe is in already (added twice): what was kept first is the game's
    _AS_MADE[key] = {path: _lines(full) for path, full in text_files(folder).items()}


def remembered(folder):
    """{path: lines} of a task try's workspace as it was before its probe went in; Unrecorded when nothing was kept."""
    kept = _AS_MADE.get(str(Path(folder).resolve()))
    if kept is None:
        raise Unrecorded(f"{folder} has no record of its files from before its probe went in, and no commit names "
                         "them: its source checks can't be read")
    return kept


def files_now(folder):
    """{path: lines} of `folder`'s text files as they are now (a test's folder; never a copy with its probe in)."""
    return {path: _lines(full) for path, full in text_files(folder).items()}


def added_lines(before, after):
    """[(path, line)] of every line `after` ({path: lines}) adds to a text file of `before`'s, in path order."""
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
    """(passed, detail) of a source_absent check of `side` against the task's `start` ({path: lines} each: committed,
    remembered or, in a test, files_now)."""
    hits = [(path, line) for path, line in added_lines(start, side) if re.search(pattern, line)]
    if not hits:
        return True, "no added line matches"
    named = "; ".join(f"{path}: {line.strip()[:120]}" for path, line in hits[:HITS])
    return False, f"{len(hits)} added line(s) match: {named}"

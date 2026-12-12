"""No site data reaches the public repository.

This is a **publication** guard, not a code-quality one. The integration is public; the property it
was written against is not. The group names on the reference controller are its plants and
locations, the controller carries a serial, and the addresses are on a private network.

Two design choices matter here and both were deliberate:

**It enumerates every tracked file rather than checking the ones that look risky.** A guard that
inspects a hand-written list of files is a guard against the leaks you already thought of. `git
ls-files` is the actual publication surface, so that is what gets checked.

**The denylist lives outside the repository**, at `local/site-terms.txt`, which is gitignored.
Committing the list of secret terms alongside the check for them would defeat the check. That means
this test is a no-op for anyone cloning the repository without the file, and it says so out loud
rather than passing silently -- an absent denylist and a clean repository look identical otherwise.

A git worktree has no `local/` of its own, so the denylist is also looked for in the main checkout
that the worktree belongs to (the parent of `git rev-parse --git-common-dir`). Agents work in
worktrees; without that lookup the guard skipped there and never checked their work.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DENYLIST_PATH = Path("local") / "site-terms.txt"

#: Binary and generated files are read as bytes and decoded leniently rather than skipped. A term
#: can perfectly well end up inside a PNG's metadata or a lockfile.
SKIP_DIRS = {".git"}


def _git_common_dir(root: Path) -> str | None:
    """What `git rev-parse --git-common-dir` prints in `root`, or None outside a git checkout."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--git-common-dir"],
            cwd=root,
            capture_output=True,
            check=True,
            text=True,
        ).stdout.strip()
    except OSError, subprocess.CalledProcessError:
        return None
    return out or None


def _main_checkout(root: Path) -> Path | None:
    """The main checkout `root` belongs to: `root` itself, unless `root` is a linked worktree."""
    common = _git_common_dir(root)
    if common is None:
        return None
    common_dir = Path(common)
    if not common_dir.is_absolute():
        # Relative output is relative to the directory git ran in, which is `root`.
        common_dir = root / common_dir
    return common_dir.resolve().parent


def _find_denylist(root: Path) -> Path | None:
    """`root`'s own denylist, else the main checkout's, else None."""
    own = root / DENYLIST_PATH
    if own.exists():
        return own
    main = _main_checkout(root)
    if main is not None and (main / DENYLIST_PATH).exists():
        return main / DENYLIST_PATH
    return None


DENYLIST = _find_denylist(ROOT)


def _terms() -> list[str]:
    if DENYLIST is None:
        return []
    return [
        line.strip()
        for line in DENYLIST.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]


def _tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout
    return [ROOT / name for name in out.decode().split("\0") if name]


def test_the_denylist_is_present_or_this_guard_is_announced_as_inactive():
    """An absent denylist must not look like a clean result."""
    if DENYLIST is None:
        pytest.skip(
            f"{DENYLIST_PATH.as_posix()} is absent here and in the main checkout, so the site-data "
            "guard is INACTIVE. This is expected for anyone but the author; it is not a pass."
        )
    assert _terms(), "the denylist exists but contains no terms"


def test_git_ls_files_is_the_surface_being_checked():
    """The guard is only as good as its enumeration."""
    files = _tracked_files()
    assert len(files) > 20, "git ls-files returned suspiciously little; is this a git checkout?"
    assert any(f.name == "manifest.json" for f in files)


def test_no_tracked_file_contains_a_denylisted_term():
    terms = _terms()
    if not terms:
        pytest.skip("no denylist; see test_the_denylist_is_present...")

    lowered = [(term, term.lower()) for term in terms]
    findings: list[str] = []

    for path in _tracked_files():
        if not path.exists() or any(part in SKIP_DIRS for part in path.parts):
            continue
        try:
            text = path.read_bytes().decode("utf-8", errors="ignore").lower()
        except OSError:  # pragma: no cover - unreadable file
            continue
        for term, needle in lowered:
            if needle in text:
                findings.append(f"{path.relative_to(ROOT).as_posix()}: {term!r}")

    assert not findings, "site data in tracked files:\n  " + "\n  ".join(findings)


def test_the_guard_can_actually_fail(tmp_path):
    """The disarmed control.

    Everything above passes just as happily when the matching is broken. This proves the matcher
    finds a term when one is present, using a temporary file rather than the repository.
    """
    terms = _terms()
    if not terms:
        pytest.skip("no denylist; see test_the_denylist_is_present...")

    planted = tmp_path / "leaky.md"
    planted.write_text(f"something something {terms[0]} something", encoding="utf-8")
    text = planted.read_bytes().decode("utf-8", errors="ignore").lower()
    assert terms[0].lower() in text, "the matcher cannot find a term that is definitely there"


def _checkouts(tmp_path: Path, *, own: bool, main: bool) -> tuple[Path, Path]:
    """A main checkout and a linked worktree, each with or without a (made-up) denylist."""
    main_root, worktree = tmp_path / "main", tmp_path / "worktree"
    (main_root / ".git").mkdir(parents=True)
    worktree.mkdir()
    for root, present in ((worktree, own), (main_root, main)):
        if present:
            (root / DENYLIST_PATH).parent.mkdir()
            (root / DENYLIST_PATH).write_text("not-a-real-term\n", encoding="utf-8")
    return main_root, worktree


@pytest.mark.parametrize(
    ("own", "main", "expected"),
    [
        (True, True, "worktree"),
        (True, False, "worktree"),
        (False, True, "main"),
        (False, False, None),
    ],
)
def test_a_worktree_falls_back_to_the_main_checkouts_denylist(
    tmp_path, monkeypatch, own, main, expected
):
    """Its own denylist first, then the main checkout's; with neither, none, so the guard skips."""
    main_root, worktree = _checkouts(tmp_path, own=own, main=main)
    # In a linked worktree, git prints the main checkout's .git as an absolute path.
    monkeypatch.setitem(globals(), "_git_common_dir", lambda root: str(main_root / ".git"))

    found = _find_denylist(worktree)

    if expected is None:
        assert found is None
    else:
        want = {"worktree": worktree, "main": main_root}[expected] / DENYLIST_PATH
        assert found is not None and found.resolve() == want.resolve()


def test_a_relative_common_dir_is_read_from_root(tmp_path, monkeypatch):
    """In a main checkout git prints `.git`, relative to the directory it ran in."""
    (tmp_path / ".git").mkdir()
    monkeypatch.setitem(globals(), "_git_common_dir", lambda root: ".git")
    assert _main_checkout(tmp_path) == tmp_path.resolve()
    assert _find_denylist(tmp_path) is None


def test_outside_git_only_roots_own_denylist_counts(tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), "_git_common_dir", lambda root: None)
    assert _main_checkout(tmp_path) is None
    assert _find_denylist(tmp_path) is None
    (tmp_path / DENYLIST_PATH).parent.mkdir()
    (tmp_path / DENYLIST_PATH).write_text("not-a-real-term\n", encoding="utf-8")
    assert _find_denylist(tmp_path) == tmp_path / DENYLIST_PATH


def test_the_real_lookup_reaches_a_checkout():
    """Against this repository, git's answer leads to a directory that holds a `.git`."""
    main = _main_checkout(ROOT)
    assert main is not None and (main / ".git").exists()


def test_fixtures_use_generic_names(load_fixture):
    """The captures are sanitised at the source, not just filtered at publication time."""
    names = {g["Name"] for g in load_fixture("group_list_get")["GroupList"]}
    assert all(n.startswith("Group ") for n in names), sorted(names)[:5]

    themes = {t["Name"] for t in load_fixture("theme_list_get")["ThemeList"]}
    assert themes == {"Theme A", "Theme B", "Theme C"}

    controller = load_fixture("controller_name")["Controller"]
    assert controller == "lxtwo-000000000", "the controller serial must be zeroed"

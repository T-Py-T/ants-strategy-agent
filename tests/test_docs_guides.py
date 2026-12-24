"""Link and command checks for the contributor guides and templates.

Issues #118 and #121 added ``docs/QUICKSTART.md`` and
``docs/DEPENDENCY_UPDATES.md`` as entry points whose commands readers copy
directly, and the pull request template once linked to a path that did not
resolve. These tests keep every repository link in those documents
pointing at a real file and heading, and every ``make`` target they name
declared in the Makefile.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.test_readme_consistency import REPO_ROOT, _make_targets

GUIDES = ("docs/QUICKSTART.md", "docs/DEPENDENCY_UPDATES.md")
LINKED_DOCUMENTS = (
    "CONTRIBUTING.md",
    "SUPPORT.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    *GUIDES,
    ".github/PULL_REQUEST_TEMPLATE.md",
)
# Absolute links to this repository's default branch are checked like relative
# ones: the pull request template must use them because GitHub resolves
# relative links in a pull request body against the pull request page.
REPOSITORY_BLOB = re.compile(
    r"^https://github\.com/T-Py-T/ants-strategy-agent/(?:blob|tree)/main/(.*)$"
)
MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCED_BLOCK = re.compile(r"^```.*?^```", re.DOTALL | re.MULTILINE)
CODE_SPAN = re.compile(r"```.*?```|`[^`\n]+`", re.DOTALL)
MAKE_INVOCATION = re.compile(r"\bmake\s+([a-zA-Z][\w-]*)")


def _repository_links(document: Path) -> list[tuple[str, Path, str]]:
    """Return (link, resolved target, anchor) for each in-repository link."""

    text = FENCED_BLOCK.sub("", document.read_text())
    links = []
    for link in MARKDOWN_LINK.findall(text):
        blob = REPOSITORY_BLOB.match(link)
        if blob:
            path_part, _, anchor = blob.group(1).partition("#")
            base = REPO_ROOT
        elif re.match(r"^[a-z][a-z0-9+.-]*:", link) or link.startswith("#"):
            continue
        else:
            path_part, _, anchor = link.partition("#")
            base = document.parent
        links.append((link, (base / path_part).resolve(), anchor))
    return links


def _heading_anchors(markdown: Path) -> set[str]:
    """GitHub's heading slugs: lowercase, punctuation dropped, spaces to dashes."""

    text = FENCED_BLOCK.sub("", markdown.read_text())
    anchors = set()
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*#*\s*$", text, re.MULTILINE):
        slug = re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")
        anchors.add(slug)
    return anchors


@pytest.mark.parametrize("guide", GUIDES)
def test_guide_exists(guide: str) -> None:
    assert (REPO_ROOT / guide).is_file(), f"{guide} is missing"


@pytest.mark.parametrize("document", LINKED_DOCUMENTS)
def test_repository_links_resolve(document: str) -> None:
    broken = []
    for link, target, anchor in _repository_links(REPO_ROOT / document):
        if not target.is_relative_to(REPO_ROOT) or not target.exists():
            broken.append(f"{link} (no such path)")
        elif anchor and target.suffix == ".md" and anchor not in _heading_anchors(target):
            broken.append(f"{link} (no heading #{anchor})")
    assert not broken, f"{document} has broken links: {broken}"


@pytest.mark.parametrize("guide", GUIDES)
def test_guide_make_targets_exist(guide: str) -> None:
    spans = CODE_SPAN.findall((REPO_ROOT / guide).read_text())
    referenced = {
        target
        for span in spans
        for line in span.splitlines()
        for target in MAKE_INVOCATION.findall(line.split("#", 1)[0])
    }
    assert referenced, f"{guide} names no make targets; the extraction is broken"
    missing = referenced - _make_targets()
    assert not missing, f"{guide} names make targets missing from Makefile: {sorted(missing)}"

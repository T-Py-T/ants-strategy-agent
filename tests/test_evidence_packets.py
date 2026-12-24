"""Integrity checks for the retained evidence packets.

Intent source: issue #117 (refresh ``results/current-evidence-v1/`` after
``main`` drift) and issue #120 (retain ``results/policy-comparison-v1/``). Each
packet is cited as reproducible evidence, so for both packets these tests check
that:

1. every ``manifest.json`` entry exists with its exact byte count and SHA-256,
   and every packet file is listed;
2. the frozen spec's runner, map, and bot hashes match the working tree;
3. ``environment.json`` carries no local user path or hostname; and
4. ``deterministic-result.json`` is the raw runner output with only the
   fields the runner fills from the wall clock removed.

Every packet file also names one code revision, so a half-refreshed packet,
the failure issue #117 describes, is caught.
"""

from __future__ import annotations

import hashlib
import json
import platform
import re
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Packet:
    name: str
    runner: str
    raw: str
    # Keys the deterministic projection drops. The benchmark runner fills
    # duration_s and avg_time from the wall clock; the comparison runner fills
    # duration_s from the wall clock and drops stderr_excerpt because bot
    # stderr wording is not game state.
    projected_out: frozenset[str]
    # current-evidence-v1 lists repository-relative paths, its spec included;
    # policy-comparison-v1 lists paths relative to the packet and names its
    # spec under benchmark_spec, so the packet can be written outside a checkout.
    artifacts_relative_to_packet: bool

    @property
    def directory(self) -> Path:
        return REPO_ROOT / "results" / self.name

    @property
    def spec_path(self) -> Path:
        return REPO_ROOT / "benchmarks" / f"{self.name}.json"

    def read(self, name: str) -> Any:
        return json.loads((self.directory / name).read_text())

    def spec(self) -> dict[str, Any]:
        return json.loads(self.spec_path.read_text())


PACKETS = (
    Packet(
        name="current-evidence-v1",
        runner="scripts/benchmark.py",
        raw="benchmark-raw.json",
        projected_out=frozenset({"duration_s", "avg_time"}),
        artifacts_relative_to_packet=False,
    ),
    Packet(
        name="policy-comparison-v1",
        runner="scripts/compare_policies.py",
        raw="comparison-raw.json",
        projected_out=frozenset({"duration_s", "stderr_excerpt"}),
        artifacts_relative_to_packet=True,
    ),
)
PACKET_IDS = [p.name for p in PACKETS]
ARTIFACT_SUFFIXES = {".json", ".md", ".replay"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest_entries(packet: Packet) -> list[tuple[Path, dict[str, Any]]]:
    manifest = packet.read("manifest.json")
    base = packet.directory if packet.artifacts_relative_to_packet else REPO_ROOT
    entries = [(base / a["path"], a) for a in manifest["artifacts"]]
    if "benchmark_spec" in manifest:
        spec = manifest["benchmark_spec"]
        entries.append((REPO_ROOT / spec["path"], spec))
    return entries


def _pinned_inputs(packet: Packet) -> list[tuple[str, str]]:
    spec = packet.spec()
    pinned = [(packet.runner, spec["runner_sha256"])]
    pinned += [(m["path"], m["sha256"]) for m in spec["maps"]]
    if "bot_under_test" in spec:
        bots = [spec["bot_under_test"], *spec["opponents"]]
    else:
        bots = spec["bots"]
    pinned += [(b["path"], b["sha256"]) for b in bots]
    return pinned


def _strings(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in (k, *_strings(v))]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return [value] if isinstance(value, str) else []


def _without(value: Any, keys: frozenset[str]) -> Any:
    if isinstance(value, dict):
        return {k: _without(v, keys) for k, v in value.items() if k not in keys}
    if isinstance(value, list):
        return [_without(v, keys) for v in value]
    return value


@pytest.mark.parametrize("packet", PACKETS, ids=PACKET_IDS)
def test_manifest_entries_match_bytes_and_sha256(packet: Packet) -> None:
    problems = []
    for path, entry in _manifest_entries(packet):
        if not path.is_file():
            problems.append(f"missing {entry['path']}")
            continue
        size = path.stat().st_size
        if size != entry["bytes"]:
            problems.append(f"{entry['path']}: {size} bytes, manifest says {entry['bytes']}")
        if _sha256(path) != entry["sha256"]:
            problems.append(f"{entry['path']}: SHA-256 differs from the manifest")
    assert not problems, problems


@pytest.mark.parametrize("packet", PACKETS, ids=PACKET_IDS)
def test_manifest_lists_the_spec_and_every_packet_file(packet: Packet) -> None:
    listed = {path.resolve() for path, _ in _manifest_entries(packet)}
    on_disk = {
        path.resolve()
        for path in packet.directory.rglob("*")
        if path.is_file()
        and path.suffix in ARTIFACT_SUFFIXES
        and path.name != "manifest.json"
    }
    expected = on_disk | {packet.spec_path.resolve()}

    def shown(paths: set[Path]) -> list[str]:
        return sorted(p.relative_to(REPO_ROOT).as_posix() for p in paths)

    assert listed == expected, {
        "unlisted": shown(expected - listed),
        "listed but absent": shown(listed - expected),
    }


@pytest.mark.parametrize("packet", PACKETS, ids=PACKET_IDS)
def test_spec_input_hashes_match_the_working_tree(packet: Packet) -> None:
    pinned = _pinned_inputs(packet)
    # A runner, at least one map, and two bots: an empty extraction must not pass.
    assert len(pinned) >= 4, pinned
    changed = [path for path, digest in pinned if _sha256(REPO_ROOT / path) != digest]
    assert not changed, f"{packet.spec_path.name} pins stale hashes for {changed}"


@pytest.mark.parametrize("packet", PACKETS, ids=PACKET_IDS)
def test_environment_record_has_no_local_paths_or_hostnames(packet: Packet) -> None:
    path_markers = ["/Users/", "/home/", "C:\\Users\\", str(Path.home()), str(REPO_ROOT)]
    hostnames = {platform.node(), socket.gethostname()}
    hostnames = {n for name in hostnames if name for n in (name, name.split(".")[0])}
    # A hostname matches only as a whole token, so a short machine name such
    # as "mac" does not match inside "macOS".
    host_patterns = [
        re.compile(r"(?<![\w-]){0}(?![\w-])".format(re.escape(name)), re.IGNORECASE)
        for name in hostnames
    ]
    leaks = []
    for text in _strings(packet.read("environment.json")):
        leaks += [(text, marker) for marker in path_markers if marker in text]
        leaks += [(text, p.pattern) for p in host_patterns if p.search(text)]
    assert not leaks, leaks


@pytest.mark.parametrize("packet", PACKETS, ids=PACKET_IDS)
def test_deterministic_result_is_raw_output_without_wall_clock_fields(packet: Packet) -> None:
    raw_text = (packet.directory / packet.raw).read_text()
    assert '"duration_s"' in raw_text, "raw output lost its wall-clock durations"
    raw = json.loads(raw_text)
    assert packet.read("deterministic-result.json") == _without(raw, packet.projected_out)


@pytest.mark.parametrize("packet", PACKETS, ids=PACKET_IDS)
def test_packet_files_name_one_code_revision(packet: Packet) -> None:
    code_sha = packet.spec()["code_sha"]
    assert len(code_sha) == 40, code_sha
    assert packet.read("manifest.json")["code_sha"] == code_sha
    assert packet.read("environment.json")["code_sha"] == code_sha
    assert code_sha in (packet.directory / "README.md").read_text()

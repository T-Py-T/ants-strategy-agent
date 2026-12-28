"""Regression coverage for retained replay visualization."""

import importlib.util
import re
import shutil
from pathlib import Path

from visualizer.visualize_locally import generate

ROOT = Path(__file__).resolve().parents[1]
VISUALIZER = ROOT / "visualizer"
REPLAY = ROOT / "results/current-evidence-v1/replay/four-player-final.replay"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _assert_page_assets_load(generated: Path) -> None:
    """The page's script and required PNG assets resolve from its folder."""
    html = generated.read_text()
    script_path = re.search(r'src="([^"]+visualizer\.js)"', html)
    data_path = re.search(r"options\.data_dir = '([^']+)'", html)
    assert script_path is not None
    assert data_path is not None

    assert (generated.parent / script_path.group(1)).resolve().is_file()
    image_dir = (generated.parent / data_path.group(1) / "img").resolve()
    for image_name in (
        "water.png",
        "hill.png",
        "playback.png",
        "fog.png",
        "toolbar.png",
    ):
        assert (image_dir / image_name).read_bytes().startswith(PNG_SIGNATURE)


def test_replay_page_references_loadable_visualizer_assets(tmp_path: Path) -> None:
    """Generated pages must resolve their scripts and required PNG assets."""
    generated = tmp_path / "nested/replay.html"
    generated.parent.mkdir()

    generate(REPLAY.read_text(), str(generated))

    _assert_page_assets_load(generated)


def test_replay_page_beside_folder_sharing_visualizer_name_prefix(
    tmp_path: Path,
) -> None:
    """Regression: asset paths came from a character-wise common prefix, so a
    page in a sibling folder such as ``visualizer_out/`` pointed one folder
    too high and loaded nothing. The visualizer is copied so the page can sit
    beside it without writing into the repository."""
    visualizer = tmp_path / "visualizer"
    visualizer.mkdir()
    shutil.copy(VISUALIZER / "visualize_locally.py", visualizer)
    shutil.copy(VISUALIZER / "replay.html.template", visualizer)
    shutil.copytree(VISUALIZER / "js", visualizer / "js")
    shutil.copytree(VISUALIZER / "data", visualizer / "data")
    spec = importlib.util.spec_from_file_location(
        "visualize_locally_copy", visualizer / "visualize_locally.py"
    )
    assert spec and spec.loader
    copy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(copy)
    generated = tmp_path / "visualizer_out" / "replay.html"
    generated.parent.mkdir()

    copy.generate(REPLAY.read_text(), str(generated))

    _assert_page_assets_load(generated)


def test_png_assets_are_exempt_from_text_normalization() -> None:
    """PNG assets must bypass repository text normalization."""
    attributes = (ROOT / ".gitattributes").read_text().splitlines()
    assert "*.png binary" in attributes

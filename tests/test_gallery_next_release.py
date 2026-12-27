from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_gallery():
    spec = importlib.util.spec_from_file_location(
        "gen_gallery_under_test",
        REPO_ROOT / "scripts" / "gen_gallery.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/gen_gallery.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LABEL = '<span class="next-release">In the next release</span>'


class GalleryNextReleaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.gallery = load_gallery()
        on_master = {
            icon
            for _, icons in self.gallery._parse_drawables()
            for icon in icons
        }
        # A release that predates iOS 27 and lacks one iOS 18 icon.
        self.released = {
            icon for icon in on_master
            if not icon.startswith("ios27_") and icon != "ios18_safari"
        }

    def _html(self, released) -> str:
        with mock.patch.object(self.gallery, "_released_icon_names", return_value=released):
            return self.gallery._generate_html()

    def _heading(self, html: str, title: str) -> str:
        match = re.search(rf'<h2 class="era-heading">.*?</span>{re.escape(title)}<span class="icon-count">.*?</h2>', html)
        self.assertIsNotNone(match, title)
        return match.group(0)

    def test_marks_a_set_and_an_icon_the_release_lacks(self) -> None:
        html = self._html(("v9.9.9", self.released))

        self.assertIn(LABEL, self._heading(html, "iOS 27"))
        self.assertNotIn(LABEL, self._heading(html, "iOS 18"))
        safari = re.search(r'<div class="icon-card"[^>]*data-name="ios18_safari".*?</div>', html, re.S)
        self.assertIsNotNone(safari)
        self.assertIn(LABEL, safari.group(0))
        self.assertIn("are on master but not in v9.9.9", html)
        # Cards in a wholly unreleased set rely on the heading, not 57 badges.
        ios27_card = re.search(r'<div class="icon-card"[^>]*data-name="ios27_[^"]+".*?</div>', html, re.S)
        self.assertNotIn("next-release", ios27_card.group(0))

    def test_check_fails_when_the_labels_are_stale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "index.html"
            out.write_text(self._html(None), encoding="utf-8")
            with mock.patch.object(self.gallery, "OUT_FILE", out), \
                 mock.patch.object(self.gallery, "_released_icon_names", return_value=("v9.9.9", self.released)):
                self.assertEqual(self.gallery.main(["--check"]), 1)


if __name__ == "__main__":
    unittest.main()

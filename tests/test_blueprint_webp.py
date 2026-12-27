from __future__ import annotations

import importlib.util
import io
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from PIL import Image


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_generator():
    spec = importlib.util.spec_from_file_location(
        "gen_blueprint_webp_under_test",
        REPO_ROOT / "scripts" / "gen_blueprint_webp.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/gen_blueprint_webp.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def png(color: tuple[int, int, int, int]) -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    image.paste(color, (2, 2, 6, 6))
    image.save(buffer, "PNG")
    return buffer.getvalue()


class BlueprintWebpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.gen = load_generator()
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.aar = root / "Blueprint.aar"
        with zipfile.ZipFile(self.aar, "w") as archive:
            archive.writestr("res/drawable-nodpi-v4/ic_nova.png", png((255, 0, 0, 255)))
            archive.writestr("res/drawable-nodpi-v4/drawer_header.png", png((0, 0, 255, 255)))
            archive.writestr("res/drawable/ic_share.xml", "<vector />")
        self.gen.OUT_DIR = root / "drawable-nodpi"
        self.gen.OUT_DIR.mkdir()
        (self.gen.OUT_DIR / "drawer_header.xml").write_text("<color />", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_main(self, *args: str) -> int:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return self.gen.main(["--aar", str(self.aar), *args])

    def test_written_logos_pass_the_check(self) -> None:
        self.assertEqual(self.run_main(), 0)

        self.assertEqual(sorted(p.name for p in self.gen.OUT_DIR.iterdir()), ["drawer_header.xml", "ic_nova.webp"])
        self.assertEqual(self.run_main("--check"), 0)

    def test_a_changed_pixel_fails_the_check(self) -> None:
        self.run_main()
        Image.open(io.BytesIO(png((254, 0, 0, 255)))).save(self.gen.OUT_DIR / "ic_nova.webp", "WEBP", lossless=True)

        self.assertEqual(self.run_main("--check"), 1)

    def test_a_logo_blueprint_no_longer_ships_fails_the_check(self) -> None:
        self.run_main()
        (self.gen.OUT_DIR / "ic_gone.webp").write_bytes((self.gen.OUT_DIR / "ic_nova.webp").read_bytes())

        self.assertEqual(self.run_main("--check"), 1)
        self.assertEqual(self.run_main(), 0)
        self.assertFalse((self.gen.OUT_DIR / "ic_gone.webp").exists())


if __name__ == "__main__":
    unittest.main()

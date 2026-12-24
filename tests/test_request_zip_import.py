"""request-zip-import against Blueprint's emailed request format (2.5.1 and 2.6.0).

tests/fixtures/request_zip/IconRequest-20261224_101500/ holds the files
Blueprint's SendIconRequest writes in email mode (no Request Manager key):
appfilter_/appmap_/theme_resources_<yyyyMMdd_HHmmss>.xml plus one
<drawable>.png per app, zipped flat as IconRequest-<stamp>.zip. The text was
built from the string templates in Blueprint-2.5.1.aar. A real request from
the v1.2.7 release APK (API 36 emulator, 2026-12-24) has the same file names,
layout and whitespace; only the apps and the PNG bytes differ. A request from
the Blueprint 2.6.0 build writes the same files.
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from unittest import mock
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "request_zip" / "IconRequest-20261224_101500"


def load_icontool():
    spec = importlib.util.spec_from_file_location("icontool_request_zip_under_test", REPO_ROOT / "scripts" / "icontool.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def zip_fixture(target: Path) -> Path:
    archive = target / f"{FIXTURE.name}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as out:
        for path in sorted(FIXTURE.iterdir()):
            out.write(path, path.name)
    return archive


class RequestZipImportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def run_import(self, input_path: Path) -> dict[str, object]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), \
                mock.patch("urllib.request.urlopen", side_effect=AssertionError("network used")):
            code = self.icontool.main(["request-zip-import", "--input", str(input_path), "--json"])
        self.assertEqual(code, 0)
        return json.loads(out.getvalue())

    def test_request_zip_becomes_records_and_appfilter_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            payload = self.run_import(zip_fixture(Path(tmp)))

        self.assertFalse(payload["network"])
        self.assertEqual(payload["status_counts"], {"already-covered": 1, "ready-to-map": 2})
        records = {record["app_name"]: record for record in payload["records"]}

        spotify = records["Spotify"]
        self.assertEqual(spotify["status"], "already-covered")
        self.assertEqual(spotify["component_info"], "ComponentInfo{com.spotify.music/com.spotify.music.MainActivity}")
        self.assertIn("tp_spotify", spotify["covered_by"])
        self.assertEqual(spotify["candidate_appfilter_item"], "")

        signal = records["Signal"]
        self.assertEqual(signal["status"], "ready-to-map")
        self.assertEqual(
            signal["candidate_appfilter_item"],
            '<item component="ComponentInfo{org.thoughtcrime.securesms/'
            'org.thoughtcrime.securesms.LauncherActivity}" drawable="ios18_messages" />',
        )

        obtainium = records["Obtainium"]
        self.assertEqual(obtainium["package"], "dev.imranr.obtainium")
        self.assertTrue(obtainium["icon_included"])
        self.assertIn('drawable="TODO_DRAWABLE"', obtainium["candidate_appfilter_item"])
        self.assertEqual(
            obtainium["request_record"]["Package name or ComponentInfo (optional)"],
            "ComponentInfo{dev.imranr.obtainium/dev.imranr.obtainium.MainActivity}",
        )

    def test_folder_of_zips_counts_repeat_requests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first = zip_fixture(Path(tmp))
            first.with_name("IconRequest-20261225_090000.zip").write_bytes(first.read_bytes())
            payload = self.run_import(Path(tmp))

        self.assertEqual(len(payload["request_files"]), 2)
        self.assertEqual(payload["requested_components"], 3)
        self.assertTrue(all(record["requests"] == 2 for record in payload["records"]))


if __name__ == "__main__":
    unittest.main()

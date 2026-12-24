from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_icontool():
    spec = importlib.util.spec_from_file_location(
        "icontool_preflight_under_test",
        REPO_ROOT / "scripts" / "icontool.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PreflightGradleTasksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def tasks(self, *argv: str) -> list[str]:
        args = self.icontool._build_parser().parse_args(["preflight", *argv])
        return self.icontool._preflight_gradle_tasks(args)

    def test_default_gate_skips_the_device_stage(self) -> None:
        self.assertEqual(self.tasks(), ["test", "lintRelease", "assembleRelease"])

    def test_device_flag_adds_the_instrumented_tests(self) -> None:
        self.assertEqual(
            self.tasks("--device"),
            ["test", "lintRelease", "assembleRelease", "connectedDebugAndroidTest"],
        )

    def test_device_flag_keeps_custom_tasks(self) -> None:
        self.assertEqual(
            self.tasks("--gradle-task", "assembleRelease", "--device"),
            ["assembleRelease", "connectedDebugAndroidTest"],
        )

    def test_device_task_is_not_run_twice(self) -> None:
        self.assertEqual(
            self.tasks("--gradle-task", "connectedDebugAndroidTest", "--device"),
            ["connectedDebugAndroidTest"],
        )


class PreflightReleaseApkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # _preflight_release_apk reads REPO_ROOT from the icontool_lib module it lives in.
        owner = sys.modules[self.icontool._preflight_release_apk.__module__]
        self.addCleanup(setattr, owner, "REPO_ROOT", owner.REPO_ROOT)
        owner.REPO_ROOT = Path(self.tmp.name)
        self.out = Path(self.tmp.name) / "app/build/outputs/apk/release"
        self.out.mkdir(parents=True)

    def apk(self, suffix: str, mtime: int) -> Path:
        path = self.out / f"com.sysadmindoc.iosicons-1.2.7-{suffix}.apk"
        path.write_bytes(b"apk")
        os.utime(path, (mtime, mtime))
        return path

    def test_unsigned_build_is_sized(self) -> None:
        unsigned = self.apk("release-unsigned", 1_000)

        self.assertEqual(self.icontool._preflight_release_apk("1.2.7"), unsigned)

    def test_newer_of_two_builds_wins(self) -> None:
        self.apk("release", 1_000)
        unsigned = self.apk("release-unsigned", 2_000)

        self.assertEqual(self.icontool._preflight_release_apk("1.2.7"), unsigned)

    def test_signed_build_is_sized(self) -> None:
        signed = self.apk("release", 2_000)
        self.apk("release-unsigned", 1_000)

        self.assertEqual(self.icontool._preflight_release_apk("1.2.7"), signed)

    def test_missing_build_names_the_signed_path(self) -> None:
        self.assertEqual(
            self.icontool._preflight_release_apk("1.2.7").name,
            "com.sysadmindoc.iosicons-1.2.7-release.apk",
        )


if __name__ == "__main__":
    unittest.main()

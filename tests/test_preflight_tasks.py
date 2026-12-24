from __future__ import annotations

import importlib.util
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


if __name__ == "__main__":
    unittest.main()

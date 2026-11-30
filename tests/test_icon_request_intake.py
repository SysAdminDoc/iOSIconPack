from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]

FORM_BODY = (
    "### App name\n\nSettings\n\n### Package name\n\nSettings\n\n"
    "### ComponentInfo (optional)\n\n_No response_\n"
)


def load_icontool():
    spec = importlib.util.spec_from_file_location("icontool_intake_under_test", REPO_ROOT / "scripts" / "icontool.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class IconRequestIntakeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def test_form_submission_without_label_is_a_request(self) -> None:
        # GitHub drops a form's label when the repo has no label by that name.
        issue = {"number": 3, "title": "[Icon] setting", "labels": [], "body": FORM_BODY}
        self.assertTrue(self.icontool._is_icon_request(issue))
        retitled = {"number": 4, "title": "please add settings", "labels": [], "body": FORM_BODY}
        self.assertTrue(self.icontool._is_icon_request(retitled))

    def test_other_issues_are_not_requests(self) -> None:
        bug = {"number": 9, "title": "[Bug] crash", "labels": [], "body": "### What happened\n\nIt crashed"}
        self.assertFalse(self.icontool._is_icon_request(bug))
        labeled = {"number": 10, "title": "x", "labels": [{"name": "icon-request"}], "body": ""}
        self.assertTrue(self.icontool._is_icon_request(labeled))

    def test_fetch_keeps_unlabeled_form_requests(self) -> None:
        page = [
            {"number": 1, "title": "[Icon] ", "labels": [], "body": FORM_BODY},
            {"number": 2, "title": "Camera", "labels": [{"name": "icon-request"}], "body": ""},
            {"number": 5, "title": "[Bug] crash", "labels": [], "body": "### What happened\n\nboom"},
            {"number": 6, "title": "[Icon] PR", "labels": [], "body": FORM_BODY, "pull_request": {}},
        ]
        endpoints: list[str] = []

        def fake_github_json(repo: str, endpoint: str, errors: list[str]) -> object:
            endpoints.append(endpoint)
            return page

        with mock.patch.object(self.icontool, "_github_json", side_effect=fake_github_json):
            issues = self.icontool._fetch_icon_request_issues("owner/repo", [])

        self.assertEqual([issue["number"] for issue in issues], [1, 2])
        self.assertTrue(all("labels=" not in endpoint for endpoint in endpoints), endpoints)

    def test_audit_flags_package_names_android_cannot_have(self) -> None:
        def form(number: int, package: str) -> dict[str, object]:
            body = f"### App name\n\nApp {number}\n\n### Package name\n\n{package}\n"
            return {"number": number, "title": "[Icon] ", "labels": [], "body": body}

        issues = [form(1, "Anaf"), form(3, "Settings"), form(7, "com.example.notes")]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.json"
            path.write_text(json.dumps(issues), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = self.icontool.main(["request-audit", "--input", str(path)])

        self.assertEqual(code, 0)
        report = out.getvalue()
        self.assertIn("needs ComponentInfo: 1", report)
        self.assertIn("malformed: 2", report)
        malformed = report.split("\nMalformed", 1)[1]
        self.assertIn("#1 App 1 (Anaf)", malformed)
        self.assertIn("#3 App 3 (Settings)", malformed)
        self.assertNotIn("com.example.notes", malformed)


if __name__ == "__main__":
    unittest.main()

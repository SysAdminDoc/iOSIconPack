from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import sys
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

        # Patch the name where _fetch_icon_request_issues looks it up.
        owner = sys.modules[self.icontool._fetch_icon_request_issues.__module__]
        with mock.patch.object(owner, "_github_json", side_effect=fake_github_json):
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

    def test_audit_reads_the_current_form(self) -> None:
        # Field labels come straight from the form, so a renamed field breaks this.
        form = (REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / "icon-request.yml").read_text(encoding="utf-8")
        labels = re.findall(r"^      label: (.+)$", form, re.MULTILINE)
        source_options = re.findall(r"^        - (It came with my phone.*|Google Play Store)$", form, re.MULTILINE)
        play_option = next(option for option in source_options if option.startswith("Google Play"))
        system_option = next(option for option in source_options if option.startswith("It came"))

        def submission(number: int, answers: dict[str, str]) -> dict[str, object]:
            body = "\n\n".join(
                f"### {label}\n\n{answers.get(label, '_No response_')}" for label in labels
            )
            return {"number": number, "title": "[Icon] ", "labels": [{"name": "icon-request"}], "body": body}

        issues = [
            submission(11, {
                "App name": "Samsung Notes",
                "Where did the app come from?": system_option,
                "Phone brand and model": "Samsung Galaxy S24",
            }),
            submission(12, {
                "App name": "Journal",
                "Where did the app come from?": play_option,
                "Play Store link": "https://play.google.com/store/apps/details?id=net.example.journal&hl=en_US",
                "Phone brand and model": "Pixel 9",
            }),
            submission(13, {
                "App name": "Notes",
                "Where did the app come from?": play_option,
                "Phone brand and model": "Pixel 9",
            }),
            submission(14, {
                "App name": "Thing",
                "Where did the app come from?": system_option,
                "Phone brand and model": "Moto G",
                "Package name or ComponentInfo (optional)": "com.example.thing/.Main",
            }),
        ]
        self.assertTrue(all(self.icontool._is_icon_request({**issue, "labels": []}) for issue in issues))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "issues.json"
            path.write_text(json.dumps(issues), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = self.icontool.main(["request-audit", "--input", str(path)])

        self.assertEqual(code, 0)
        report = out.getvalue()
        self.assertIn("system apps by phone model: 1", report)
        self.assertIn("#11 Samsung Notes (no package): Samsung Galaxy S24", report.split("\nSystem apps", 1)[1])
        self.assertIn("#12 Journal (net.example.journal)", report.split("\nNeeds ComponentInfo", 1)[1])
        self.assertIn(
            "#14 Thing (com.example.thing): ComponentInfo{com.example.thing/com.example.thing.Main}",
            report.split("\nReady to map", 1)[1],
        )
        self.assertIn("malformed: 1", report)
        self.assertIn("#13 Notes", report.split("\nMalformed", 1)[1])

    def test_form_offers_every_set_in_the_catalog(self) -> None:
        form = (REPO_ROOT / ".github" / "ISSUE_TEMPLATE" / "icon-request.yml").read_text(encoding="utf-8")
        block = form.split("id: eras", 1)[1].split("\n  - type:", 1)[0]
        offered = set(re.findall(r"^        - (.+)$", block, re.MULTILINE))
        catalog = set(self.icontool.ERA_CATEGORY.values()) - {"Third Party"}
        self.assertEqual(offered, catalog)


if __name__ == "__main__":
    unittest.main()

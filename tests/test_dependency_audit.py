from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def load_icontool():
    spec = importlib.util.spec_from_file_location(
        "icontool_under_test",
        REPO_ROOT / "scripts" / "icontool.py",
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load scripts/icontool.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DependencyAuditHelpersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.icontool = load_icontool()

    def test_latest_stable_filters_prereleases(self) -> None:
        latest = self.icontool._latest_stable_version(
            ["8.12.0", "9.0.0-alpha01", "8.13.0", "9.0.0-rc01", "9.7.0-milestone-2"]
        )

        self.assertEqual(latest, "8.13.0")

    def test_osv_vuln_ids_extracts_ids(self) -> None:
        ids = self.icontool._osv_vuln_ids(
            {"vulns": [{"id": "GHSA-test-1"}, {"id": "CVE-2099-0001"}, {}]}
        )

        self.assertEqual(ids, ["GHSA-test-1", "CVE-2099-0001"])

    def test_unreachable_pillow_advisory_is_annotated_until_code_uses_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp) / "clean.py"
            clean.write_text("from PIL import Image\n", encoding="utf-8")
            user = Path(tmp) / "user.py"
            user.write_text("from PIL import ImageMath\n", encoding="utf-8")

            reachable, unreachable = self.icontool._split_unreachable_advisories(
                "pillow", ["GHSA-rr9w-vmjp-9cg9", "GHSA-new-0001"], [clean]
            )
            self.assertEqual(reachable, ["GHSA-new-0001"])
            self.assertEqual([item["id"] for item in unreachable], ["GHSA-rr9w-vmjp-9cg9"])
            self.assertIn("ImageMath", unreachable[0]["reason"])

            reachable, unreachable = self.icontool._split_unreachable_advisories(
                "pillow", ["GHSA-rr9w-vmjp-9cg9"], [clean, user]
            )
            self.assertEqual(reachable, ["GHSA-rr9w-vmjp-9cg9"])
            self.assertEqual(unreachable, [])

    def test_parenthesized_import_makes_the_pillow_advisory_reachable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user = Path(tmp) / "user.py"
            user.write_text(
                "try:\n    from PIL import (\n        Image, ImageChops, ImageMath,\n    )\n"
                "except ImportError:\n    pass\n",
                encoding="utf-8",
            )
            unrelated = Path(tmp) / "unrelated.py"
            unrelated.write_text("from PIL import (\n    Image,\n)\nImageMath = None\n", encoding="utf-8")

            reachable, _ = self.icontool._split_unreachable_advisories(
                "pillow", ["GHSA-rr9w-vmjp-9cg9"], [user]
            )
            self.assertEqual(reachable, ["GHSA-rr9w-vmjp-9cg9"])

            reachable, _ = self.icontool._split_unreachable_advisories(
                "pillow", ["GHSA-rr9w-vmjp-9cg9"], [unrelated]
            )
            self.assertEqual(reachable, [])

    def test_gradle_wrapper_version_parses_distribution_url(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            properties = Path(tmp) / "gradle-wrapper.properties"
            properties.write_text(
                "distributionUrl=https\\://services.gradle.org/distributions/gradle-8.13-bin.zip\n",
                encoding="utf-8",
            )

            version = self.icontool._gradle_wrapper_version(properties)

        self.assertEqual(version, "8.13")

    def test_toolchain_apply_updates_mutates_only_workspace_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            versions = workspace / self.icontool.VERSIONS_KT.relative_to(REPO_ROOT)
            requirements = workspace / self.icontool.REQUIREMENTS_TXT.relative_to(REPO_ROOT)
            wrapper = workspace / self.icontool.GRADLE_WRAPPER_PROPERTIES.relative_to(REPO_ROOT)
            versions.parent.mkdir(parents=True)
            requirements.parent.mkdir(parents=True, exist_ok=True)
            wrapper.parent.mkdir(parents=True)
            versions.write_bytes(
                b'object Versions {\n'
                b'    const val gradle = "8.12.0"\n'
                b'    const val kotlin = "2.2.21"\n'
                b'    const val blueprint = "2.5.1"\n'
                b'}\n'
            )
            requirements.write_text("Pillow>=10.0.0\n", encoding="utf-8")
            wrapper.write_text(
                "distributionSha256Sum=" + "a" * 64 + "\n"
                "distributionUrl=https\\://services.gradle.org/distributions/gradle-8.13-bin.zip\n",
                encoding="utf-8",
            )

            errors = self.icontool._toolchain_apply_updates(
                workspace,
                [
                    {"id": "agp", "name": "Android Gradle Plugin", "latest": "8.13.0"},
                    {"id": "pillow", "name": "Pillow", "latest": "12.0.0"},
                    {
                        "id": "gradle-wrapper",
                        "name": "Gradle wrapper",
                        "latest": "9.2.1",
                        "distribution_sha256": "b" * 64,
                    },
                ],
            )

            self.assertEqual(errors, [])
            self.assertIn('const val gradle = "8.13.0"', versions.read_text(encoding="utf-8"))
            # The repo is LF everywhere; a rehearsal must not turn a touched file into CRLF.
            self.assertNotIn(b"\r", versions.read_bytes())
            self.assertEqual(requirements.read_text(encoding="utf-8"), "Pillow>=12.0.0\n")
            wrapper_text = wrapper.read_text(encoding="utf-8")
            self.assertIn("gradle-9.2.1-bin.zip", wrapper_text)
            self.assertIn("distributionSha256Sum=" + "b" * 64 + "\n", wrapper_text)
            self.assertNotIn("a" * 64, wrapper_text)

    def test_toolchain_wrapper_bump_refuses_pinned_checksum_without_new_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            wrapper = workspace / self.icontool.GRADLE_WRAPPER_PROPERTIES.relative_to(REPO_ROOT)
            wrapper.parent.mkdir(parents=True)
            original = (
                "distributionSha256Sum=" + "a" * 64 + "\n"
                "distributionUrl=https\\://services.gradle.org/distributions/gradle-8.14.9-bin.zip\n"
            )
            wrapper.write_text(original, encoding="utf-8")

            errors = self.icontool._toolchain_apply_updates(
                workspace,
                [{"id": "gradle-wrapper", "name": "Gradle wrapper", "latest": "9.9.4"}],
            )

            self.assertEqual(len(errors), 1)
            self.assertIn("distributionSha256Sum", errors[0])
            self.assertEqual(wrapper.read_text(encoding="utf-8"), original)

    def test_rehearsal_gradle_step_writes_hashes_for_upgraded_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            gradle = workspace / "gradlew"

            without = self.icontool._toolchain_gradle_command(workspace, gradle, ["assembleRelease"])
            (workspace / "gradle").mkdir()
            (workspace / "gradle" / "verification-metadata.xml").write_text("<verification-metadata/>\n")
            with_metadata = self.icontool._toolchain_gradle_command(workspace, gradle, ["assembleRelease"])

        self.assertEqual(without, [str(gradle), "assembleRelease", "--no-daemon"])
        self.assertEqual(
            with_metadata,
            [str(gradle), "--write-verification-metadata", "sha256", "assembleRelease", "--no-daemon"],
        )

    def test_shipped_verification_metadata_pins_sha256(self) -> None:
        text = (REPO_ROOT / "gradle" / "verification-metadata.xml").read_bytes()

        self.assertNotIn(b"\r\n", text)
        self.assertIn(b"<verify-metadata>true</verify-metadata>", text)
        self.assertIn(b'<trust file=".*-sources[.]jar" regex="true"/>', text)
        # aapt2 ships one jar per OS; a Windows-only list breaks Linux and macOS builds.
        for platform in (b"windows", b"linux", b"osx"):
            self.assertRegex(text, rb'artifact name="aapt2-[^"]+-' + platform + rb'\.jar"')


if __name__ == "__main__":
    unittest.main()

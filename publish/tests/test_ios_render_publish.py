import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


PROJECT = Path(__file__).resolve().parents[2]
POD_NAME = "KuiklyA2UIIOSRender"
SCRIPT = "ios_render_internal_publish.sh"


class IOSRenderPublishTest(unittest.TestCase):
    def setUp(self):
        directory = PROJECT / "build" / "verification"
        directory.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=directory)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "publish").mkdir()
        shutil.copy2(PROJECT / "publish" / SCRIPT, self.root / "publish" / SCRIPT)
        self.template = self.root / f"{POD_NAME}.podspec"
        shutil.copy2(PROJECT / self.template.name, self.template)
        self.original = self.template.read_text()
        self.environment = {
            **os.environ,
            "GIT_AUTHOR_NAME": "Pod Publish Test",
            "GIT_AUTHOR_EMAIL": "pod-test@example.invalid",
            "GIT_COMMITTER_NAME": "Pod Publish Test",
            "GIT_COMMITTER_EMAIL": "pod-test@example.invalid",
            "GIT_TERMINAL_PROMPT": "0",
            "A2UI_VERSION": "1.0.1",
            "KUIKLY_VERSION": "2.30.0-beta",
        }
        for key in ("POD_SPECS_BRANCH", "A2UI_POD_SOURCE_TAG"):
            self.environment.pop(key, None)
        self.source = self.root / "source"
        self.source.mkdir()
        self.git(self.source, "init", "--initial-branch=main")
        (self.source / "LICENSE").write_text("test source\n")
        self.git(self.source, "add", "LICENSE")
        self.git(self.source, "commit", "-m", "Test source")
        self.git(self.source, "tag", "1.0.1")
        self.environment["A2UI_POD_SOURCE_GIT"] = self.source.as_uri()
        self.specs = self.root / "specs.git"
        self.git(self.root, "init", "--bare", "--initial-branch=main", str(self.specs))
        self.seed = self.root / "seed"
        self.git(self.root, "clone", str(self.specs), str(self.seed))
        (self.seed / ".keep").write_text("")
        self.git(self.seed, "add", ".keep")
        self.git(self.seed, "commit", "-m", "Test Specs")
        self.git(self.seed, "push", "origin", "main")
        self.environment["POD_SPECS_REPO_URL"] = self.specs.as_uri()

    def git(self, directory, *arguments):
        return subprocess.run(
            ["git", "-C", str(directory), *arguments], env=self.environment,
            capture_output=True, text=True, check=True, timeout=15,
        ).stdout.strip()

    def run_script(self, mode="prepare", **environment):
        return subprocess.run(
            ["sh", str(self.root / "publish" / SCRIPT), mode], cwd=self.root,
            env={**self.environment, **environment}, capture_output=True,
            text=True, timeout=30,
        )

    def output(self, version="1.0.1"):
        return self.root / "build" / "podspec" / version / f"{POD_NAME}.podspec"

    def published_content(self, branch="main"):
        return self.git(self.specs, "show", f"{branch}:{POD_NAME}/1.0.1/{POD_NAME}.podspec")

    def assert_success(self, result):
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_prepare_freezes_release_fields_without_changing_template(self):
        before = self.git(self.specs, "rev-parse", "main")
        result = self.run_script()
        self.assert_success(result)
        content = self.output().read_text()
        self.assertIn("spec.version          = '1.0.1'", content)
        self.assertIn("_kuikly_version = '2.30.0-beta'", content)
        self.assertIn(f":git => '{self.source.as_uri()}', :tag => '1.0.1'", content)
        self.assertNotIn("ENV[", content)
        self.assertIn("spec.dependency 'KuiklyIOSRender', _kuikly_version", content)
        self.assertEqual(self.original, self.template.read_text())
        self.assertEqual(before, self.git(self.specs, "rev-parse", "main"))

    def test_prepare_needs_no_specs_url_or_commit_identity(self):
        self.assert_success(self.run_script(
            POD_SPECS_REPO_URL="", GIT_AUTHOR_NAME="", GIT_AUTHOR_EMAIL="",
        ))

    def test_publish_pushes_spec_and_cleans_temporary_clone(self):
        self.assert_success(self.run_script("publish"))
        self.assertEqual(self.output().read_text().strip(), self.published_content())
        self.assertEqual([], list(self.output().parent.glob("specs-work.*")))
        self.assertEqual(self.original, self.template.read_text())

    def test_identical_republish_does_not_create_another_commit(self):
        self.assert_success(self.run_script("publish"))
        before = self.git(self.specs, "rev-parse", "main")
        result = self.run_script("publish")
        self.assert_success(result)
        self.assertIn("Already published", result.stdout)
        self.assertEqual(before, self.git(self.specs, "rev-parse", "main"))

    def test_different_content_cannot_overwrite_a_published_version(self):
        self.assert_success(self.run_script("publish"))
        before = self.git(self.specs, "rev-parse", "main")
        result = self.run_script("publish", KUIKLY_VERSION="2.31.0-beta")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(before, self.git(self.specs, "rev-parse", "main"))

    def test_existing_json_spec_cannot_be_overwritten(self):
        path = self.seed / POD_NAME / "1.0.1" / f"{POD_NAME}.podspec.json"
        path.parent.mkdir(parents=True)
        path.write_text('{"name":"KuiklyA2UIIOSRender","version":"1.0.1"}\n')
        self.git(self.seed, "add", ".")
        self.git(self.seed, "commit", "-m", "Existing JSON spec")
        self.git(self.seed, "push", "origin", "main")
        result = self.run_script("publish")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("already exists", result.stderr)

    def test_missing_source_tag_prevents_publication(self):
        before = self.git(self.specs, "rev-parse", "main")
        result = self.run_script("publish", A2UI_POD_SOURCE_TAG="missing")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("publish the source tag first", result.stderr)
        self.assertEqual(before, self.git(self.specs, "rev-parse", "main"))

    def test_explicit_source_tag_and_specs_branch(self):
        self.git(self.source, "tag", "release/1.0.1")
        self.git(self.seed, "checkout", "-b", "release")
        self.git(self.seed, "push", "origin", "release")
        before = self.git(self.specs, "rev-parse", "main")
        self.assert_success(self.run_script(
            "publish", A2UI_POD_SOURCE_TAG="release/1.0.1", POD_SPECS_BRANCH="release",
        ))
        self.assertIn(":tag => 'release/1.0.1'", self.published_content("release"))
        self.assertEqual(before, self.git(self.specs, "rev-parse", "main"))

    def test_push_rejection_is_reported_and_clone_is_cleaned(self):
        hook = self.specs / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        before = self.git(self.specs, "rev-parse", "main")
        result = self.run_script("publish")
        self.assertNotEqual(0, result.returncode)
        self.assertNotIn("Published:", result.stdout)
        self.assertEqual(before, self.git(self.specs, "rev-parse", "main"))
        self.assertEqual([], list(self.output().parent.glob("specs-work.*")))

    def test_invalid_or_snapshot_versions_are_rejected(self):
        for key in ("A2UI_VERSION", "KUIKLY_VERSION"):
            for version in ("../escape", "1.0.1-SNAPSHOT", "1.0.1-2.1.21", "1.0"):
                with self.subTest(key=key, version=version):
                    result = self.run_script(**{key: version})
                    self.assertNotEqual(0, result.returncode)
                    self.assertIn(key, result.stderr)

    def test_missing_release_parameters_are_rejected(self):
        for key in ("A2UI_VERSION", "KUIKLY_VERSION", "A2UI_POD_SOURCE_GIT"):
            with self.subTest(key=key):
                result = self.run_script(**{key: ""})
                self.assertNotEqual(0, result.returncode)
                self.assertIn(key, result.stderr)

    def test_changed_template_is_rejected_instead_of_publishing_wrong_fields(self):
        self.template.write_text(self.original.replace("spec.version", "spec.changed_version"))
        result = self.run_script()
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Expected exactly one podspec field", result.stderr)
        self.assertFalse(self.output().exists())

    def test_invalid_mode_is_rejected(self):
        result = self.run_script("invalid")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("Usage:", result.stderr)

    def test_source_string_is_escaped_as_a_ruby_literal(self):
        self.assert_success(self.run_script(A2UI_POD_SOURCE_GIT="https://example.invalid/a'b.git"))
        self.assertIn("a\\'b.git", self.output().read_text())
        if shutil.which("ruby"):
            result = subprocess.run(
                ["ruby", "-c", str(self.output())], capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(0, result.returncode, result.stderr)


if __name__ == "__main__":
    unittest.main()

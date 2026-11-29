"""Packaging must exclude sensitive/generated files even when tracked."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

spec = importlib.util.spec_from_file_location("package_submission", Path(__file__).resolve().parents[1] / "package_submission.py")
packaging = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packaging)


class PackagingTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git("init", "-q")
        self.write("src/app.py", "print('hello')\n")
        self.git("add", ".")
        self.git("-c", "user.name=Packaging test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "initial")
        self.output = self.root / "dist/source.zip"

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_excludes_tracked_secrets_and_builds_and_records_local_changes(self):
        forbidden = [".env", "services/.env.local", ".aws/credentials", "secrets.json",
                     "target/app.jar", ".venv/file", "nested/__pycache__/cached.pyc",
                     "node_modules/pkg/index.js", "server.key", "old.zip"]
        for name in forbidden:
            self.write(name, "not for distribution")
        self.write(".env.example", "ANALYTICS_MODE=live\n")
        self.git("add", ".")
        self.write("new.py", "print('local file')\n")
        self.write(".gitignore", "ignored.txt\n")
        self.write("ignored.txt", "excluded")
        result = packaging.package_project(self.root, self.output)
        with zipfile.ZipFile(self.output) as archive:
            names = set(archive.namelist())
            self.assertFalse(names.intersection(forbidden))
            self.assertNotIn("ignored.txt", names)
            self.assertIn(".env.example", names)
            self.assertIn("new.py", names)
            self.assertFalse(any(name.startswith(".git/") for name in names))
            manifest = json.loads(archive.read(packaging.MANIFEST))
        self.assertTrue(manifest["workingTreeDirty"])
        self.assertEqual(40, len(manifest["sourceCommit"]))
        self.assertEqual(self.output.stat().st_size, result["sizeBytes"])

    def test_runtime_datasets_survive_packaging_and_extraction(self):
        name = "services/python-analytics/analytics_service/datasets/table.csv"
        self.write(name, "amount,is_fraud\n10,0\n20,1\n")
        self.git("add", name)
        packaging.package_project(self.root, self.output)
        with zipfile.ZipFile(self.output) as archive:
            self.assertEqual((self.root / name).read_bytes(), archive.read(name))

    def test_oversize_does_not_replace_previous_archive(self):
        self.output.parent.mkdir()
        self.output.write_bytes(b"previous archive")
        with self.assertRaisesRegex(ValueError, "limit"):
            packaging.package_project(self.root, self.output, max_bytes=1)
        self.assertEqual(b"previous archive", self.output.read_bytes())
        self.assertEqual([], list(self.output.parent.glob("*.tmp")))

    def test_embedded_private_key_fails_without_exposing_it(self):
        self.write("src/config.txt", "-----BEGIN " + "PRIVATE KEY-----\nsecret body")
        with self.assertRaisesRegex(ValueError, "Possible embedded credential") as error:
            packaging.package_project(self.root, self.output)
        self.assertNotIn("secret body", str(error.exception))
        self.assertFalse(self.output.exists())

    def test_groq_credential_is_rejected_without_echoing_it(self):
        token = 'gsk_' + 'A' * 48
        self.write('src/config.txt', 'api_key=' + token)
        with self.assertRaisesRegex(ValueError, 'Possible embedded credential') as error:
            packaging.package_project(self.root, self.output)
        self.assertNotIn(token, str(error.exception))
        self.assertFalse(self.output.exists())

    def test_locally_deleted_tracked_file_is_omitted(self):
        self.write("README.md", "Project\n")
        (self.root / "src/app.py").unlink()
        packaging.package_project(self.root, self.output)
        with zipfile.ZipFile(self.output) as archive:
            self.assertNotIn("src/app.py", archive.namelist())


if __name__ == "__main__":
    unittest.main()

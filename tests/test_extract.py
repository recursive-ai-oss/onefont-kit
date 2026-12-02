import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import support  # noqa: F401
from onefont_kit import cases, cli, sources


class FakeFormat:
    FORMAT = "fake"

    @staticmethod
    def extract(meta, base):
        return {f"cases/{n}/case.json": f"{n}\n".encode() for n in meta["names"]}


class ExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "demo" / "src").mkdir(parents=True)
        (root / "demo" / "src" / "extract.json").write_text(json.dumps({"format": "fake", "names": ["a", "b"]}))
        self.suites, self.old = root, cases.SUITES
        cases.SUITES = root
        self.fmt, self.old_formats = {"fake": FakeFormat}, sources.formats
        sources.formats = lambda: self.fmt

    def tearDown(self):
        cases.SUITES, sources.formats = self.old, self.old_formats
        self.tmp.cleanup()

    def run_cli(self, *args):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = cli.main(["extract", "--suite", "demo", *args])
        return code, err.getvalue()

    def test_check_fails_when_a_committed_file_differs_is_missing_or_extra(self):
        out = self.suites / "demo" / "src" / "cases"
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual((out / "a" / "case.json").read_bytes(), b"a\n")
        self.assertEqual(self.run_cli("--check")[0], 0)
        (out / "a" / "case.json").write_bytes(b"edited\n")
        code, err = self.run_cli("--check")
        self.assertEqual(code, 1)
        self.assertIn("a/case.json", err)
        (out / "a" / "case.json").write_bytes(b"a\n")
        (out / "b" / "case.json").unlink()
        self.assertEqual(self.run_cli("--check")[0], 1)
        (out / "b" / "case.json").write_bytes(b"b\n")
        (out / "stray.txt").write_bytes(b"")
        self.assertEqual(self.run_cli("--check")[0], 1)
        # Writing again removes what the extractor did not make.
        self.assertEqual(self.run_cli()[0], 0)
        self.assertFalse((out / "stray.txt").exists())
        self.assertEqual(self.run_cli("--check")[0], 0)


if __name__ == "__main__":
    unittest.main()

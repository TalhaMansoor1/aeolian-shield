"""CLI tests: demo comparison table and export command."""
import contextlib
import io
import json
import os
import tempfile
import unittest

from aeolian_shield.cli import main, run_demo


class TestCli(unittest.TestCase):
    def test_demo_prints_comparison(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            comparison = run_demo()
        output = stream.getvalue()
        self.assertIn("SYNTHETIC", output)
        self.assertIn("Evacuation time", output)
        self.assertEqual(len(comparison["scenarios"]), 2)

    def test_main_demo(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["demo"]), 0)

    def test_main_export_json_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "result.json")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(
                    main(["export", "--format", "json",
                          "--output", path]), 0)
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
            self.assertTrue(payload["synthetic"])
            self.assertIn("metrics", payload["result"])

    def test_main_export_csv_stdout(self):
        stream = io.StringIO()
        with contextlib.redirect_stdout(stream):
            self.assertEqual(main(["export", "--format", "csv"]), 0)
        self.assertIn("evacuation_time_ticks", stream.getvalue())


if __name__ == "__main__":
    unittest.main()

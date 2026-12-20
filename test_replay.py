import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Inexact, ROUND_DOWN, localcontext
from hashlib import sha256
from pathlib import Path

import replay


ROOT = Path(__file__).resolve().parent
HEADER = "date,open,high,low,close\n"
WARMUP = "".join(f"2024-01-{i:02d},50,52,48,50\n" for i in range(1, 15))


class Replay(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "bars.csv"

    def simulate(self, bar, **options):
        self.path.write_text(HEADER + WARMUP + "2024-01-15," + bar + "\n")
        out = io.StringIO()
        with redirect_stdout(out):
            replay.replay(path=self.path, **options)
        return out.getvalue()

    def test_whole_bar_beyond_limit(self):
        # Equity includes the reserve and withdrawals exactly once.
        for bar, improved, stress in [
            ("38,40,37,39", "17809.00", "17791.00"),
            ("56,57,54,55", "21007.00", "20993.00"),
        ]:
            with self.subTest(bar=bar):
                self.assertIn("CPT incl withdrawals  " + improved, self.simulate(bar, first="buy"))
                text = self.simulate(bar, first="buy", gaps=False)
                self.assertIn("CPT incl withdrawals  " + stress, text)
                self.assertIn("1 range-constrained", text)

    def test_limit_inside_bar(self):
        text = self.simulate("40,45,39,42", first="buy", gaps=False)
        self.assertIn("CPT incl withdrawals  18400.00", text)
        self.assertIn("0 range-constrained", text)

    def test_report_keeps_half_cents_in_decimal(self):
        # 20400 + 7 * 1.005 = 20407.035. Rounding a binary float gives 20407.03.
        text = self.simulate("53.005,54,51,52", first="buy")
        self.assertIn("CPT incl withdrawals  20407.04", text)
        self.assertIn("Withdrawn 185.52, ending account 20221.52", text)

    def test_synthetic_replay_with_foreign_precision(self):
        # Repeat the same synthetic gap under a caller with very different settings.
        for gaps, wealth in [(True, "17809.00"), (False, "17791.00")]:
            sample = "38,40,37,39"
            expected = self.simulate(sample, first="buy", gaps=gaps)
            with localcontext() as ctx:
                ctx.clear_flags()
                ctx.prec, ctx.rounding = 6, ROUND_DOWN
                ctx.traps[Inexact] = True
                actual = self.simulate(sample, first="buy", gaps=gaps)
                self.assertFalse(ctx.flags[Inexact])
            self.assertEqual(actual, expected)
            self.assertIn("CPT incl withdrawals  " + wealth, actual)

    def copy_project(self):
        folder = self.path.parent / "project"
        folder.mkdir()
        for name in ("cpt.py", "audit.py", "replay.py", "sensitivity.py", "hashes.txt",
                     "test_cpt.py", "test_replay.py"):
            shutil.copyfile(ROOT / name, folder / name)
        data = (HEADER + WARMUP + "2024-01-15,50,52,48,50\n2024-01-16,38,40,37,39\n").encode()
        (folder / "bars.csv").write_bytes(data)
        return folder, dict(os.environ, SOXL_BARS_SHA256=sha256(data).hexdigest())

    def run_script(self, folder, env, script):
        return subprocess.run([sys.executable, "-O", "-B", str(folder / script)],
                              cwd=self.path.parent, capture_output=True, text=True, env=env)

    def test_missing_pinned_session_stops_replay_and_audit(self):
        folder, env = self.copy_project()
        for script in ("replay.py", "audit.py"):
            run = self.run_script(folder, env, script)
            self.assertEqual(run.returncode, 0, run.stderr)
        bars = folder / "bars.csv"
        rows = bars.read_bytes().splitlines(keepends=True)
        del rows[8]  # The shortened CSV still has 15 sorted, valid sessions.
        bars.write_bytes(b"".join(rows))
        for script in ("replay.py", "audit.py"):
            with self.subTest(script=script):
                run = self.run_script(folder, env, script)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("bars.csv", run.stderr)
                self.assertEqual(run.stdout, "")

    def test_audit_does_not_need_market_data(self):
        folder, env = self.copy_project()
        (folder / "bars.csv").unlink()
        self.assertNotEqual(self.run_script(folder, env, "audit.py").returncode, 0)
        del env["SOXL_BARS_SHA256"]
        run = self.run_script(folder, env, "audit.py")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("bars.csv", run.stdout)
        with (folder / "cpt.py").open("a") as stream:
            stream.write("# changed after verification\n")
        run = self.run_script(folder, env, "audit.py")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("cpt.py", run.stderr)
        self.assertEqual(run.stdout, "")

    def test_two_sides_and_open_priority(self):
        for first, withdrawal in [("buy", "175.12"), ("sell", "182.00")]:
            text = self.simulate("50,55,40,50", first=first)
            self.assertIn("2 fills 1 ambiguous", text)
            self.assertIn("Withdrawn " + withdrawal, text)
            gap = self.simulate("53,55,40,50", first=first)
            self.assertIn("2 fills 0 ambiguous", gap)
            self.assertIn("Withdrawn 185.50", gap)

    def test_invalid_rows_and_empty_windows(self):
        for bad in ["", HEADER, HEADER + WARMUP.splitlines()[0], HEADER + WARMUP.replace("52", "NaN"),
                    HEADER + WARMUP.replace("48", "51"), HEADER + WARMUP.replace("50,52", "53,52"),
                    HEADER + WARMUP.replace("50", "5__0"),
                    HEADER + WARMUP.replace("2024-01-01", "2024-02-30"),
                    HEADER + WARMUP + WARMUP, HEADER + WARMUP + "2024-01-14,50,52,48,50\n",
                    HEADER + WARMUP + "2024-01-15,1,2,1\n", HEADER + WARMUP + "2024-01-15,1,2,0,1\n",
                    HEADER.replace("open", "close") + WARMUP]:
            self.path.write_text(bad)
            with self.subTest(sample=bad[-35:]), self.assertRaises(ValueError):
                replay.replay("buy", path=self.path)
        self.path.write_text(HEADER + WARMUP)
        with self.assertRaisesRegex(ValueError, "eligible"):
            replay.replay("buy", "2040", path=self.path)

    def test_bad_modes(self):
        for first, begin, gaps in [("other", "2020", True), ("sell", "2020", "False"),
                                   ("buy", "2024-02-30", True), ("buy", "", False)]:
            with self.subTest(first=first, begin=begin, gaps=gaps), self.assertRaises(ValueError):
                replay.replay(first, begin, gaps)

    def test_script_does_not_use_working_directory_csv(self):
        folder, env = self.copy_project()
        self.path.write_text("unrelated data\n")
        run = self.run_script(folder, env, "replay.py")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("2024-01-14 2024-01-16 buy first", run.stdout)
        del env["SOXL_BARS_SHA256"]
        run = self.run_script(folder, env, "replay.py")
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn("Unpinned bars.csv", run.stderr)

    def test_sensitivity_import_has_no_side_effects(self):
        run = subprocess.run([sys.executable, "-B", "-c", "import sensitivity"],
                             cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout, "")

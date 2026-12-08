import csv
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "pyco_plot.py"
sys.path.insert(0, str(SCRIPT.parent))
import pyco_plot

# Engine "b-x" has a '-' in its name, like the builds ALB compares; "loose.mata" matches no family.
TABLE = """name;a-runtime;a-result;b-x-runtime;b-x-result
alpha/1.mata;0.5;true;1.0;true
alpha/2.mata;TO;TO;2.0;false
alpha/3.mata;0;true;ERR;ERR
beta/1.mata;4.0;false;8.0;false
beta/2.mata;ERR;ERR;TO;TO
loose.mata;1.0;true;1.0;true
"""


class PycoPlotTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.table = self.directory / "results.csv"
        self.table.write_text(TABLE)

    def plot(self, *options, check=True):
        outdir = self.directory / "report"
        process = subprocess.run(
            [sys.executable, str(SCRIPT), "--output-dir", str(outdir), *options, str(self.table)],
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if check:
            self.assertEqual(process.returncode, 0, process.stderr)
        return outdir, process

    def test_box_plot_without_families(self):
        outdir, _ = self.plot()
        for fmt in ("pdf", "png"):
            self.assertTrue((outdir / f"box-runtime.{fmt}").stat().st_size > 0)
        self.assertEqual(list(outdir.glob("*by-family*")), [])

    def test_family_regex(self):
        outdir, _ = self.plot("--family", "^([^/]+)/", "--timeout", "10")
        for fmt in ("pdf", "png"):
            self.assertTrue((outdir / f"box-runtime.{fmt}").stat().st_size > 0)
            self.assertTrue((outdir / f"box-runtime-by-family.{fmt}").stat().st_size > 0)
        for extension in ("md", "tex", "csv"):
            self.assertTrue((outdir / f"summary-runtime-by-family.{extension}").stat().st_size > 0)
            self.assertTrue((outdir / f"summary-by-family-runtime.{extension}").stat().st_size > 0)

        with (outdir / "summary-runtime-by-family.csv").open(newline="") as table:
            rows = {(row["family"], row["engine"]): row for row in csv.DictReader(table)}
        # family, engine: instances, finished, timeouts, errors, median, geomean, total
        expected = {
            ("alpha", "a"): (3, 2, 1, 0, 0.25, 0.5, 0.5),
            ("alpha", "b-x"): (3, 2, 0, 1, 1.5, math.sqrt(2), 3.0),
            ("beta", "a"): (2, 1, 0, 1, 4.0, 4.0, 4.0),
            ("beta", "b-x"): (2, 1, 1, 0, 8.0, 8.0, 8.0),
            ("?", "a"): (1, 1, 0, 0, 1.0, 1.0, 1.0),
            ("?", "b-x"): (1, 1, 0, 0, 1.0, 1.0, 1.0),
        }
        self.assertEqual(set(rows), set(expected))
        for key, (instances, finished, timeouts, errors, median, geomean, total) in expected.items():
            row = rows[key]
            self.assertEqual(
                [int(row[column]) for column in ("instances", "finished", "timeouts", "errors")],
                [instances, finished, timeouts, errors],
                key,
            )
            for column, value in (("median", median), ("geomean", geomean), ("total", total)):
                self.assertAlmostEqual(float(row[column]), value, msg=f"{key} {column}")
        # Statuses no run ended in are left out.
        self.assertNotIn("memouts", next(iter(rows.values())))

    def test_family_regex_needs_one_group(self):
        _, process = self.plot("--family", "^[^/]+/", check=False)
        self.assertEqual(process.returncode, 2)
        self.assertIn("exactly one capture group", process.stderr)


class AxisLabelTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(pyco_plot.axis_label("runtime"), "runtime [s]")
        self.assertEqual(pyco_plot.axis_label("maxrss"), "maxrss [kB]")
        self.assertEqual(pyco_plot.axis_label("states"), "states")


if __name__ == "__main__":
    unittest.main()

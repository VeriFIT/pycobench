import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from src import pyco_results, pycobench

SRC = Path(pycobench.__file__).resolve().parent


class MultiParameterInstanceTest(unittest.TestCase):
    """An instance with several input files keeps every metric under its own column."""

    def table(self, directory, repeat):
        log = directory / f"rep-{repeat}.log"
        subprocess.run(
            [
                sys.executable,
                str(SRC / "pycobench.py"),
                "--conf",
                str(directory / "config.yaml"),
                "--output",
                str(log),
            ],
            input="lhs-1.mata;rhs-1.mata\nlhs-2.mata;rhs-2.mata\n",
            text=True,
            capture_output=True,
            check=True,
            timeout=30,
        )
        table = directory / f"rep-{repeat}.csv"
        subprocess.run(
            [
                sys.executable,
                str(SRC / "pyco_proc.py"),
                "--csv",
                "--params-num",
                "2",
                "--output",
                str(table),
                str(log),
            ],
            capture_output=True,
            check=True,
            timeout=30,
        )
        return table

    def test_metrics_line_up_with_the_header(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            program = directory / "program.py"
            program.write_text("import sys\nprint('inclusion: 1.5')\nprint('result: ' + sys.argv[2])\n")
            (directory / "config.yaml").write_text(json.dumps({"eng": {"cmd": f"{sys.executable} {program} $1 $2"}}))
            tables = [self.table(directory, repeat) for repeat in (1, 2)]
            merged = directory / "merged.csv"
            subprocess.run(
                [
                    sys.executable,
                    str(SRC / "pyco_merge.py"),
                    "-o",
                    str(merged),
                    *map(str, tables),
                ],
                capture_output=True,
                check=True,
                timeout=30,
            )

            expected = {
                "lhs-1.mata;rhs-1.mata": "rhs-1.mata",
                "lhs-2.mata;rhs-2.mata": "rhs-2.mata",
            }
            for path in (tables[0], merged):
                with path.open(newline="") as fd:
                    rows = list(csv.DictReader(fd, delimiter=";"))
                self.assertEqual({row["name"]: row["eng-result"] for row in rows}, expected)
                for row in rows:
                    self.assertNotIn(None, row)  # no cell beyond the header
                    self.assertEqual(float(row["eng-inclusion"]), 1.5)

            results = pyco_results.load(merged)
            self.assertEqual(sorted(results.instances), sorted(expected))


if __name__ == "__main__":
    unittest.main()

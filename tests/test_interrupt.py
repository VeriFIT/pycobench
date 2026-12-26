"""Tests that interrupting pycobench stops the benchmarks that are still queued."""

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

PYCOBENCH = Path(__file__).resolve().parents[1] / "src" / "pycobench.py"


class InterruptTest(unittest.TestCase):
    def test_ctrl_c_starts_no_further_benchmarks(self):
        with tempfile.TemporaryDirectory() as tmp:
            started = Path(tmp) / "started"
            benchmark = Path(tmp) / "benchmark.sh"
            benchmark.write_text(f'echo "$1" >> {started}\nexec sleep 0.5\n')
            config = Path(tmp) / "config.yaml"
            config.write_text(f"slow:\n  cmd: sh {benchmark} $1\n")
            process = subprocess.Popen(
                [sys.executable, PYCOBENCH, "--conf", config, "--jobs", "2", "--output", Path(tmp) / "tasks.csv"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                process.stdin.write(b"".join(b"%d\n" % i for i in range(40)))
                process.stdin.close()
                deadline = time.monotonic() + 30
                while not started.exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                self.assertTrue(started.exists(), "no benchmark started")
                # As a terminal does, signal the whole foreground process group.
                os.killpg(process.pid, signal.SIGINT)
                self.assertNotEqual(process.wait(timeout=5), 0)
                self.assertLess(len(started.read_text().split()), 10)
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()


if __name__ == "__main__":
    unittest.main()

"""tools/stop_runner.py stops only this checkout's runner: a second scraper's (another checkout, another display) stays."""
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import stop_runner  # noqa: E402


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux only")
class CheckoutOf(unittest.TestCase):
    def _run(self, folder, script):
        with open(os.path.join(folder, "task_runner.py"), "w") as f:
            f.write("import time; time.sleep(30)\n")
        p = subprocess.Popen([sys.executable, script], cwd=folder)
        self.addCleanup(p.kill)
        time.sleep(0.3)   # (until it has exec'd Python: before that its command line is this test's)
        return p.pid

    def test_relative_and_absolute(self):
        with tempfile.TemporaryDirectory() as d:
            d = os.path.realpath(d)
            self.assertEqual(stop_runner._checkout_of(self._run(d, "task_runner.py")), d)
            self.assertEqual(stop_runner._checkout_of(self._run(d, os.path.join(d, "task_runner.py"))), d)

    def test_other_checkout_not_listed(self):
        with tempfile.TemporaryDirectory() as d:
            pid = self._run(d, "task_runner.py")
            self.assertNotIn(pid, stop_runner._runner_pids())

    def test_gone(self):
        self.assertIsNone(stop_runner._checkout_of(2 ** 22 + 7))


if __name__ == "__main__":
    unittest.main()

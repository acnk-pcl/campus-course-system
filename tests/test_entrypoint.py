import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from campus.core import Campus
from campus.demo import DEMO_PASSWORD


class EntryPointTest(unittest.TestCase):
    def test_creates_demo_without_gui_and_protects_existing_data(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "演示.db"
            command = [sys.executable, "-X", "utf8", "-B", "-m", "campus", "--init-demo", str(path)]
            created = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(created.returncode, 0, created.stderr)
            before = path.read_bytes()
            repeated = subprocess.run(command, capture_output=True, text=True, encoding="utf-8")
            self.assertNotEqual(repeated.returncode, 0)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(Campus(path).login("student", DEMO_PASSWORD).role, "student")

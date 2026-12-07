import unittest
from pathlib import Path


class SeedTest(unittest.TestCase):
    def test_checkout_contains_project_brief(self):
        self.assertTrue(Path(__file__).with_name("README.md").is_file())

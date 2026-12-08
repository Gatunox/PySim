import json
import os
import tempfile
import unittest
from datetime import date, timedelta

from core.Context import Context
from core.data_manager import BaseManager
from core.models import Bank
from lib.jsonfile import write_json


class TestDataFiles(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "banks.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_an_unreadable_file_is_kept_apart_not_written_over(self):
        with open(self.path, "w") as f:
            f.write('[{"name": "half a sa')
        manager = BaseManager(self.path, Bank)
        manager.load()
        self.assertEqual(manager.data, [])
        self.assertEqual(manager.set_aside_to, self.path + ".corrupt")
        with open(self.path + ".corrupt") as f:
            self.assertEqual(f.read(), '[{"name": "half a sa')
        manager.save()
        with open(self.path + ".corrupt") as f:  # still there after a save
            self.assertEqual(f.read(), '[{"name": "half a sa')

    def test_a_missing_file_starts_empty(self):
        manager = BaseManager(self.path, Bank)
        manager.load()
        self.assertEqual((manager.data, manager.set_aside_to), ([], None))

    def test_write_json_leaves_no_temporary_file(self):
        write_json(self.path, {"a": 1})
        with open(self.path) as f:
            self.assertEqual(json.load(f), {"a": 1})
        self.assertEqual(os.listdir(self.dir.name), ["banks.json"])


class TestStan(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.context = object.__new__(Context)  # only the STAN part
        self.context.stan_file_path = os.path.join(self.dir.name, "stan.json")
        self.context.stan_counter, self.context.last_stan_date = 4, date.today()

    def tearDown(self):
        self.dir.cleanup()

    def test_set_next_stan(self):
        self.assertEqual(self.context.peek_next_stan(), "000005")
        self.context.set_next_stan(123)
        self.assertEqual(self.context.get_next_stan(), "000123")
        self.assertEqual(self.context.get_next_stan(), "000124")
        with open(self.context.stan_file_path) as f:
            self.assertEqual(json.load(f)["stan_counter"], 124)

    def test_next_stan_starts_over_each_day(self):
        self.context.last_stan_date = date.today() - timedelta(days=1)
        self.assertEqual(self.context.peek_next_stan(), "000001")
        self.assertEqual(self.context.get_next_stan(), "000001")


if __name__ == "__main__":
    unittest.main()

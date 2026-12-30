import importlib.util
import pathlib
import sqlite3
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sync_entries", ROOT / "scripts" / "sync-entries.py")
sync_entries = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync_entries)


class SyncEntriesTest(unittest.TestCase):
    def test_source_config_has_books_6_and_27(self):
        cfg = sync_entries.SOURCE_CONFIG
        self.assertEqual(cfg[6]["csv"], "009_First_Lessons_in_the_Swatow_Dialect.csv")
        self.assertEqual(cfg[27]["csv"], "010_Tie_Siann_Tsap_Ngou_Im.csv")

    def test_section_insert_is_idempotent(self):
        con = sqlite3.connect(":memory:")
        con.executescript(
            "CREATE TABLE sections (id INTEGER PRIMARY KEY, source_id INT, title TEXT, sort_order INT);"
        )
        for _ in range(2):
            con.execute(sync_entries.section_insert_sql(6, "LESSON I. it's"))
        n = con.execute("SELECT COUNT(*) FROM sections").fetchone()[0]
        self.assertEqual(n, 1)


if __name__ == "__main__":
    unittest.main()

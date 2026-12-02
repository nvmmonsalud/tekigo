import unittest

from jidou_kit import status


class StatusTests(unittest.TestCase):
    # 機能ID: 0270273
    def test_register_status(self):
        store = {}
        self.assertEqual(status.register_status(store, {"id": "S1", "received_on": "2024-06-01"})["status"], "受付")
        self.assertIn("S1", store)

    # 機能ID: 0270274
    def test_import_punch(self):
        rows = status.import_punch([], [{"id": "S1", "received_on": "2024-06-01"}])
        self.assertEqual(rows[0]["status"], "取込")
        with self.assertRaises(ValueError):
            status.import_punch(rows, [{"id": "S1", "received_on": "2024-06-02"}])

    # 機能ID: 0270275
    def test_ingest_online_status(self):
        rec = status.ingest_online_status({"id": "S1", "received_on": "2024-06-01"})
        self.assertEqual(rec["id"], "S1")
        self.assertEqual(rec["status"], "取込")

    # 機能ID: 0270276
    def test_warn_not_required(self):
        self.assertTrue(status.warn_not_required({"id": "S1", "status_required": False})["warning"])
        self.assertFalse(status.warn_not_required({"id": "S2"})["warning"])

    # 機能ID: 0270277
    def test_amend_status(self):
        store = {"S1": {"id": "S1", "received_on": "2024-06-01"}}
        self.assertEqual(status.amend_status(store, "S1", {"received_on": "2024-06-02"})["received_on"],
                         "2024-06-02")

    # 機能ID: 0270278
    def test_check_import(self):
        errors = status.check_import([{"id": "A"}, {"id": "A"}])
        self.assertEqual([e["error"] for e in errors], ["missing received_on", "duplicate", "missing received_on"])

    # 機能ID: 0270279
    def test_error_list(self):
        self.assertEqual(len(status.error_list([{"id": "A"}])["errors"]), 1)

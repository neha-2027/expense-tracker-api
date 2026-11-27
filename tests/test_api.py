import os
import tempfile
import unittest

from app import create_app


class ExpenseApiTests(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        self.client = create_app(self.db_path).test_client()

    def tearDown(self):
        os.close(self.db_fd)
        os.unlink(self.db_path)

    def add(self, **overrides):
        payload = {"title": "Lunch", "amount": 120.5, "category": "Food", "date": "2026-11-20"}
        payload.update(overrides)
        return self.client.post("/expenses", json=payload)

    def test_health(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json(), {"status": "ok"})

    def test_create_and_fetch(self):
        res = self.add()
        self.assertEqual(res.status_code, 201)
        body = res.get_json()
        self.assertEqual(body["category"], "food")  # normalised to lowercase
        fetched = self.client.get(f"/expenses/{body['id']}")
        self.assertEqual(fetched.status_code, 200)
        self.assertEqual(fetched.get_json()["title"], "Lunch")

    def test_validation_errors(self):
        res = self.client.post("/expenses", json={"title": "", "amount": -5, "date": "20-11-2026"})
        self.assertEqual(res.status_code, 400)
        details = res.get_json()["details"]
        for field in ("title", "amount", "category", "date"):
            self.assertIn(field, details)

    def test_rejects_non_json_body(self):
        res = self.client.post("/expenses", data="hello", content_type="text/plain")
        self.assertEqual(res.status_code, 400)

    def test_rejects_boolean_amount(self):
        self.assertEqual(self.add(amount=True).status_code, 400)

    def test_list_filters_and_pagination(self):
        self.add(title="A", category="food", date="2026-11-01")
        self.add(title="B", category="travel", date="2026-11-02")
        self.add(title="C", category="food", date="2026-10-15")

        food = self.client.get("/expenses?category=food").get_json()
        self.assertEqual(food["total"], 2)

        nov = self.client.get("/expenses?month=2026-11").get_json()
        self.assertEqual(nov["total"], 2)

        page = self.client.get("/expenses?per_page=1&page=2").get_json()
        self.assertEqual(len(page["items"]), 1)
        self.assertEqual(page["total"], 3)

    def test_bad_query_params(self):
        self.assertEqual(self.client.get("/expenses?month=November").status_code, 400)
        self.assertEqual(self.client.get("/expenses?page=abc").status_code, 400)

    def test_patch_updates_only_given_fields(self):
        exp_id = self.add().get_json()["id"]
        res = self.client.patch(f"/expenses/{exp_id}", json={"amount": 99})
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertEqual(body["amount"], 99.0)
        self.assertEqual(body["title"], "Lunch")

    def test_patch_missing_and_empty(self):
        self.assertEqual(self.client.patch("/expenses/999", json={"amount": 5}).status_code, 404)
        exp_id = self.add().get_json()["id"]
        self.assertEqual(self.client.patch(f"/expenses/{exp_id}", json={}).status_code, 400)

    def test_delete(self):
        exp_id = self.add().get_json()["id"]
        self.assertEqual(self.client.delete(f"/expenses/{exp_id}").status_code, 204)
        self.assertEqual(self.client.get(f"/expenses/{exp_id}").status_code, 404)
        self.assertEqual(self.client.delete(f"/expenses/{exp_id}").status_code, 404)

    def test_summary(self):
        self.add(amount=100, category="food", date="2026-11-01")
        self.add(amount=50, category="food", date="2026-11-02")
        self.add(amount=300, category="travel", date="2026-11-03")
        self.add(amount=999, category="food", date="2026-10-03")

        body = self.client.get("/summary?month=2026-11").get_json()
        self.assertEqual(body["count"], 3)
        self.assertEqual(body["total"], 450.0)
        self.assertEqual(body["by_category"][0]["category"], "travel")

        all_time = self.client.get("/summary").get_json()
        self.assertEqual(all_time["count"], 4)

    def test_sql_injection_attempt_is_harmless(self):
        self.add()
        res = self.client.get("/expenses?category=food'; DROP TABLE expenses;--")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.get("/expenses").get_json()["total"], 1)

    def test_unknown_route_returns_json_404(self):
        res = self.client.get("/nope")
        self.assertEqual(res.status_code, 404)
        self.assertIn("error", res.get_json())


if __name__ == "__main__":
    unittest.main()

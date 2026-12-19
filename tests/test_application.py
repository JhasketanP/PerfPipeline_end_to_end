import unittest
from application.app import app, sessions, lock

class ApplicationTests(unittest.TestCase):
    def setUp(self):
        with lock:
            sessions.clear()
        self.client = app.test_client()

    def login(self):
        response = self.client.post("/api/login", json={"username": "user0001", "password": "demo0001"})
        self.assertEqual(response.status_code, 200)
        return {"Authorization": "Bearer " + response.get_json()["token"]}

    def test_health(self):
        self.assertEqual(self.client.get("/health").get_json(), {"status": "ok"})

    def test_invalid_login(self):
        self.assertEqual(self.client.post("/api/login", json={"username": "user0001", "password": "wrong"}).status_code, 401)
        self.assertEqual(self.client.post("/api/login", json=[]).status_code, 400)
        self.assertEqual(self.client.post("/api/login", json={"username": "user0001", "password": "é"}).status_code, 401)

    def test_journey(self):
        headers = self.login()
        self.assertEqual(self.client.get("/api/products", headers=headers).status_code, 200)
        response = self.client.get("/api/search?q=mouse", headers=headers)
        self.assertEqual(response.get_json()["products"][0]["id"], "P001")
        self.assertEqual(self.client.post("/api/cart", headers=headers, json={"product_id": "P001", "quantity": 2}).status_code, 200)
        order = self.client.post("/api/order", headers=headers)
        self.assertEqual(order.status_code, 201)
        self.assertEqual(order.get_json()["total"], 1398)
        self.assertEqual(order.get_json()["item_count"], 2)
        self.assertEqual(self.client.post("/api/order", headers=headers).status_code, 409)
        self.assertEqual(self.client.post("/api/logout", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/api/products", headers=headers).status_code, 401)

    def test_session_isolation(self):
        first, second = self.login(), self.login()
        self.assertNotEqual(first, second)
        self.client.post("/api/cart", headers=first, json={"product_id": "P001", "quantity": 1})
        self.assertEqual(self.client.post("/api/order", headers=second).status_code, 409)
        self.client.post("/api/logout", headers=second)
        self.assertEqual(self.client.post("/api/order", headers=first).status_code, 201)

    def test_bad_inputs_and_auth(self):
        self.assertEqual(self.client.get("/api/products").status_code, 401)
        h = self.login()
        self.assertEqual(self.client.get("/api/search", headers=h).status_code, 400)
        self.assertEqual(self.client.post("/api/cart", headers=h, json={"product_id": "BAD", "quantity": 1}).status_code, 404)
        self.assertEqual(self.client.post("/api/cart", headers=h, json={"product_id": "P001", "quantity": True}).status_code, 400)

if __name__ == "__main__":
    unittest.main()

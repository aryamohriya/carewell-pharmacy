"""Run: python -m unittest -v test_app. Uses a disposable SQLite test database."""
import os
import secrets
import tempfile
import unittest

temp = tempfile.TemporaryDirectory()
os.environ["SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["DATABASE_URL"] = "sqlite:///" + temp.name + "/test.db"
os.environ["ADMIN_EMAIL"] = "test-admin@example.com"
os.environ["ADMIN_PASSWORD"] = "test-admin-password-only"
os.environ.pop("VERCEL", None)
os.environ.pop("COOKIE_SECURE", None)

from app import app, db, Product, Order, User

class PharmacyTest(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        app.config["TESTING"] = True

    def get(self, path, expected=200):
        result = self.client.get(path)
        self.assertEqual(result.status_code, expected, path)
        return result

    def post(self, path, fields=None, expected=200):
        with self.client.session_transaction() as session:
            token = session.get("csrf_token")
        self.assertTrue(token)
        result = self.client.post(path, data={"csrf_token": token, **(fields or {})}, follow_redirects=True)
        self.assertEqual(result.status_code, expected, path)
        return result

    def test_complete_flow(self):
        self.assertIn(b"Care that feels", self.get("/").data)
        with self.get("/static/assets/hero.webp") as response:
            self.assertEqual(response.mimetype, "image/webp")
        with self.get("/static/fullstack.css") as response:
            self.assertEqual(response.mimetype, "text/css")
        self.assertIn(b"Digital thermometer", self.get("/?q=thermometer").data)
        self.assertNotIn(b"Gentle hand wash", self.get("/?category=First+aid").data)
        self.get("/admin", 302)
        self.get("/product/1")
        self.get("/cart")
        self.get("/register")
        self.assertEqual(self.client.post("/register", data={}).status_code, 400)
        self.post("/register", {"name":"Sample Customer","email":"sample@example.com",
                                "password":"test-password","confirm":"test-password"})
        self.get("/admin", 403)
        self.post("/cart/add/1")
        result = self.post("/cart/update/1", {"quantity":"2"})
        self.assertIn(b"178", result.data)
        self.assertIn(b"Demo order #", self.post("/checkout", {"demo_agree":"yes"}).data)
        with app.app_context():
            self.assertEqual(db.session.get(Product, 1).stock, 33)
            order = Order.query.one()
            order_id = order.id
            self.assertEqual(order.total,178)
            self.assertEqual(order.status,"Pending")
            self.assertEqual(order.items[0].quantity,2)
            self.assertNotEqual(User.query.filter_by(email="sample@example.com").one().password_hash,
                                "test-password")
        self.post("/logout")
        self.get("/login")
        self.post("/login", {"email":"sample@example.com","password":"wrong"})
        self.get("/orders",302)
        self.post("/login", {"email":"sample@example.com","password":"test-password"})
        self.assertIn(b"Order #",self.get("/orders").data)
        self.post("/logout")
        self.get("/register")
        self.post("/register", {"name":"Another Customer","email":"another@example.com",
                                "password":"other-password","confirm":"other-password"})
        self.assertIn(b"No orders yet",self.get("/orders").data)
        self.post("/logout")
        self.get("/admin/login")
        self.post("/admin/login", {"email":"sample@example.com","password":"test-password"})
        self.get("/admin",302)
        self.post("/admin/login", {"email":"test-admin@example.com","password":"test-admin-password-only"})
        self.assertIn(b"Pending orders",self.get("/admin").data)
        self.get("/admin/products")
        self.get("/admin/products/new")
        self.get("/admin/products/1/edit")
        self.assertIn(b"Sample Customer",self.get("/admin/customers").data)
        self.assertIn(b"Pending", self.get("/admin/orders").data)
        self.post(f"/admin/orders/{order_id}/status", {"status":"Confirmed"})
        self.post(f"/admin/orders/{order_id}/status", {"status":"Cancelled"})
        self.post(f"/admin/orders/{order_id}/status", {"status":"Cancelled"})
        with app.app_context():
            self.assertEqual(db.session.get(Product,1).stock,35)
            self.assertEqual(db.session.get(Order,order_id).status,"Cancelled")
        self.post("/admin/products/new", {"name":"Sample bandage","category":"First aid","description":"Sample",
                                         "price":"55","stock":"3","image":"bandages.webp"})
        with app.app_context():
            p = Product.query.filter_by(name="Sample bandage").one()
            product_id = p.id
        self.post(f"/admin/products/{product_id}/edit", {"name":"New sample bandage","category":"First aid",
                            "description":"Updated sample","price":"65","stock":"4","image":"bandages.webp"})
        self.assertIn(b"New sample bandage",self.get("/admin").data)
        self.post(f"/admin/products/{product_id}/toggle")
        self.get(f"/product/{product_id}",404)
        self.assertNotIn(b"New sample bandage",self.get("/").data)
        self.post(f"/admin/products/{product_id}/toggle")
        self.get(f"/product/{product_id}")
        self.post("/logout")
        self.get("/admin/products",302)

if __name__ == "__main__":
    unittest.main()

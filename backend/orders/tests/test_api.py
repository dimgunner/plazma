import json

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from orders.models import Customer, Membership, Order, Payment


class ApiFlowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo")

    def setUp(self):
        self.order = Order.objects.get(number="853933")

    def test_public_demo_read_and_flow(self):
        response = self.client.get("/api/v1/orders/853933/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["number"], "853933")
        self.assertEqual(data["processedCount"], 9)
        self.assertEqual(data["totalKopecks"], 13178600)
        self.assertEqual(data["invoice"]["kind"], "preliminary")
        self.assertTrue(data["invoice"]["available"])

        pdf_response = self.client.get("/api/v1/orders/853933/invoice.pdf")
        self.assertEqual(pdf_response.status_code, 200)
        self.assertEqual(pdf_response["Content-Type"], "application/pdf")
        self.assertEqual(pdf_response["X-Frame-Options"], "SAMEORIGIN")
        self.assertTrue(b"".join(pdf_response.streaming_content).startswith(b"%PDF"))

        payload = {
            "status": "matched",
            "supplierName": "Тройник ПВХ для наружной канализации DN160/110, 45°",
            "supplierSku": "DEMO-010",
            "unitPriceKopecks": 1240000,
            "shippingEta": "3-5 рабочих дней после оплаты",
            "isMock": True,
        }
        response = self.client.patch(
            "/api/v1/orders/853933/items/10/",
            data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["totalKopecks"], 18138600)

        response = self.client.post("/api/v1/orders/853933/complete-matching/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["processingStatus"], "offer_ready")
        self.assertEqual(response.json()["invoice"]["kind"], "full")

        response = self.client.post("/api/v1/orders/853933/confirm/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["processingStatus"], "confirmed")

        response = self.client.post(
            "/api/v1/orders/853933/pay/",
            **{"HTTP_IDEMPOTENCY_KEY": "api-key-1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["paymentStatus"], "paid")
        response = self.client.post(
            "/api/v1/orders/853933/pay/",
            **{"HTTP_IDEMPOTENCY_KEY": "api-key-1"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Payment.objects.filter(idempotency_key="api-key-1").count(), 1)

        history = self.client.get("/api/v1/orders/853933/history/").json()["results"]
        self.assertTrue(any(entry["toStatus"] == "paid" for entry in history))

        response = self.client.post("/api/v1/orders/853933/ship/")
        self.assertEqual(response.json()["processingStatus"], "shipped")
        response = self.client.post("/api/v1/orders/853933/accept/")
        self.assertEqual(response.json()["processingStatus"], "completed")

        pdf_response = self.client.get("/api/v1/orders/853933/invoice.pdf")
        self.assertEqual(pdf_response.status_code, 200)

    def test_invalid_action_returns_domain_error(self):
        response = self.client.post("/api/v1/orders/853933/confirm/")
        self.assertEqual(response.status_code, 409)
        data = response.json()
        self.assertEqual(data["code"], "invalid_status_transition")

    def test_unknown_order_returns_404(self):
        response = self.client.get("/api/v1/orders/000000/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["code"], "not_found")

    def test_cancel_requires_reason_and_refreshes_state(self):
        response = self.client.post(
            "/api/v1/orders/853933/cancel/",
            data=json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["code"], "reason_required")

        response = self.client.post(
            "/api/v1/orders/853933/cancel/",
            data=json.dumps({"reason": "no longer needed"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["processingStatus"], "cancelled")
        self.assertEqual(data["paymentStatus"], "invoiced_unpaid")
        self.assertTrue(data["invoice"]["available"])
        self.assertEqual(data["invoice"]["kind"], "preliminary")
        pdf_response = self.client.get("/api/v1/orders/853933/invoice.pdf")
        self.assertEqual(pdf_response.status_code, 200)

    def test_invoice_issue_endpoint(self):
        response = self.client.post(
            "/api/v1/orders/853933/invoice/issue/",
            data=json.dumps({"kind": "full"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "matching_incomplete")

        response = self.client.post(
            "/api/v1/orders/853933/invoice/issue/",
            data=json.dumps({"kind": "preliminary"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["invoice"]["version"], 2)
        self.assertEqual(response.json()["invoice"]["kind"], "preliminary")

    def test_meta_endpoint(self):
        response = self.client.get("/api/v1/meta/statuses/")
        self.assertEqual(response.status_code, 200)
        codes = {entry["code"] for entry in response.json()["processing"]}
        self.assertIn("cancelled", codes)
        payment_codes = {entry["code"] for entry in response.json()["payment"]}
        self.assertEqual(payment_codes, {"not_invoiced", "invoiced_unpaid", "paid", "refunded"})


@override_settings(DEMO_MODE=False)
class ApiPermissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo")
        cls.order = Order.objects.get(number="853933")
        User = get_user_model()
        cls.manager = User.objects.create_user(username="mgr", password="pass", is_staff=True)
        cls.buyer = User.objects.create_user(username="own-buyer", password="pass")
        Membership.objects.create(user=cls.buyer, customer=cls.order.customer, role="buyer_admin")
        other = Customer.objects.create(name="Other", inn="1111111111")
        cls.foreign = User.objects.create_user(username="foreign", password="pass")
        Membership.objects.create(user=cls.foreign, customer=other, role="buyer_admin")

    def test_anonymous_cannot_read_when_demo_mode_disabled(self):
        response = self.client.get("/api/v1/orders/853933/")
        self.assertIn(response.status_code, (401, 403))

    def test_foreign_buyer_cannot_read_or_act(self):
        self.client.login(username="foreign", password="pass")
        response = self.client.get("/api/v1/orders/853933/")
        self.assertEqual(response.status_code, 403)
        response = self.client.post("/api/v1/orders/853933/cancel/", data=json.dumps({"reason": "x"}), content_type="application/json")
        self.assertEqual(response.status_code, 403)

    def test_owner_buyer_can_read_and_manager_can_match(self):
        self.client.login(username="own-buyer", password="pass")
        response = self.client.get("/api/v1/orders/853933/")
        self.assertEqual(response.status_code, 200)
        response = self.client.patch(
            "/api/v1/orders/853933/items/10/",
            data=json.dumps({"status": "matched", "supplierName": "x", "unitPriceKopecks": 100}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 403)

        self.client.logout()
        self.client.login(username="mgr", password="pass")
        response = self.client.patch(
            "/api/v1/orders/853933/items/10/",
            data=json.dumps({"status": "matched", "supplierName": "x", "unitPriceKopecks": 100}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["totalKopecks"], 13178600 + 400)

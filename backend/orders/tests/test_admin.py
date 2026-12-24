from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from orders.models import Order
from orders.services.workflow import current_invoice


class OrderAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo")
        cls.order = Order.objects.get(number="853933")
        User = get_user_model()
        cls.manager = User.objects.create_superuser(
            username="admin-test",
            email="admin@example.com",
            password="admin-test-password",
        )

    def setUp(self):
        self.client.force_login(self.manager)

    def test_change_form_renders(self):
        response = self.client.get(
            reverse("admin:orders_order_change", args=[self.order.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "853933")
        self.assertContains(response, "Тройник DN160/110 45°")

    def test_inline_match_updates_invoice_and_total(self):
        items = list(self.order.items.order_by("line_no"))
        data = {
            "customer": str(self.order.customer_id),
            "number": self.order.number,
            "currency": self.order.currency,
            "comment": self.order.comment,
            "is_demo": "on",
            "items-TOTAL_FORMS": str(len(items)),
            "items-INITIAL_FORMS": str(len(items)),
            "items-MIN_NUM_FORMS": "0",
            "items-MAX_NUM_FORMS": "1000",
            "_save": "Save",
        }
        for index, item in enumerate(items):
            prefix = f"items-{index}"
            values = {
                "id": item.pk,
                "order": self.order.pk,
                "quantity": item.quantity,
                "supplier_name": item.supplier_name or "",
                "supplier_sku": item.supplier_sku or "",
                "unit_price_kopecks": item.unit_price_kopecks or "",
                "shipping_eta": item.shipping_eta or "",
                "match_status": item.match_status,
            }
            if item.is_demo:
                values["is_demo"] = "on"
            if item.line_no == 10:
                values.update(
                    {
                        "quantity": 4,
                        "supplier_name": "Тройник ПВХ для наружной канализации DN160/110, 45°",
                        "supplier_sku": "DEMO-010",
                        "unit_price_kopecks": 1240000,
                        "shipping_eta": "3-5 рабочих дней после оплаты",
                        "match_status": "matched",
                        "is_demo": "on",
                    }
                )
            for field, value in values.items():
                data[f"{prefix}-{field}"] = str(value)

        response = self.client.post(
            reverse("admin:orders_order_change", args=[self.order.pk]),
            data,
        )
        self.assertEqual(response.status_code, 302)
        order = Order.objects.get(pk=self.order.pk)
        self.assertEqual(order.total_kopecks, 18138600)
        item = order.items.get(line_no=10)
        self.assertEqual(item.match_status, "matched")
        self.assertEqual(item.line_total_kopecks, 4960000)
        invoice = current_invoice(order)
        self.assertEqual(invoice.kind, "preliminary")
        self.assertEqual(invoice.version, 2)
        self.assertEqual(invoice.total_kopecks, 18138600)

    def test_admin_complete_matching_action(self):
        order = self.order
        item = order.items.get(line_no=10)
        item.supplier_name = "Тройник"
        item.supplier_sku = "DEMO-010"
        item.unit_price_kopecks = 1240000
        item.match_status = "matched"
        item.save()
        response = self.client.post(
            reverse("admin:orders_order_changelist"),
            {
                "action": "action_complete_matching",
                "_selected_action": [str(order.pk)],
            },
        )
        self.assertEqual(response.status_code, 302)
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "offer_ready")
        self.assertEqual(current_invoice(order).kind, "full")

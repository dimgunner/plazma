from io import BytesIO

from django.core.management import call_command
from django.test import TestCase

from invoices.pdf import render_invoice_pdf
from orders.models import Order, Payment
from orders.services.money import format_amount, format_kopecks
from orders.services.status_machine import DomainError
from orders.services.workflow import (
    accept_order,
    cancel_order,
    complete_matching,
    confirm_offer,
    current_invoice,
    match_item,
    pay_order,
    request_changes,
    ship_order,
)


class MoneyTests(TestCase):
    def test_format_kopecks(self):
        self.assertEqual(format_kopecks(13178600), "131 786,00 руб.")
        self.assertEqual(format_kopecks(18138600), "181 386,00 руб.")
        self.assertEqual(format_kopecks(0), "0,00 руб.")
        self.assertEqual(format_kopecks(None), "—")
        self.assertEqual(format_amount(203800), "2 038,00")


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo")

    def setUp(self):
        self.order = Order.objects.get(number="853933")

    def test_seed_state(self):
        self.assertEqual(self.order.processing_status, "matching")
        self.assertEqual(self.order.payment_status, "invoiced_unpaid")
        self.assertEqual(self.order.total_kopecks, 13178600)
        self.assertEqual(self.order.items.count(), 10)
        self.assertEqual(self.order.invoices.count(), 1)
        invoice = current_invoice(self.order)
        self.assertEqual(invoice.kind, "preliminary")
        self.assertEqual(invoice.total_kopecks, 13178600)
        self.assertEqual(invoice.snapshot["matchedCount"], 9)

    def test_full_buyer_scenario(self):
        order = self.order
        match_item(
            order,
            10,
            {
                "status": "matched",
                "supplierName": "Тройник ПВХ для наружной канализации DN160/110, 45°",
                "supplierSku": "DEMO-010",
                "unitPriceKopecks": 1240000,
                "shippingEta": "3-5 рабочих дней после оплаты",
                "isMock": True,
            },
        )
        order.refresh_from_db()
        self.assertEqual(order.total_kopecks, 18138600)
        invoice = current_invoice(order)
        self.assertEqual(invoice.kind, "preliminary")
        self.assertEqual(invoice.total_kopecks, 18138600)
        self.assertEqual(invoice.version, 2)

        complete_matching(order)
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "offer_ready")
        invoice = current_invoice(order)
        self.assertEqual(invoice.kind, "full")
        self.assertEqual(invoice.total_kopecks, 18138600)

        confirm_offer(order)
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "confirmed")
        self.assertEqual(order.payment_status, "invoiced_unpaid")

        pay_order(order, idempotency_key="flow-key")
        order.refresh_from_db()
        self.assertEqual(order.payment_status, "paid")
        self.assertEqual(Payment.objects.filter(idempotency_key="flow-key").count(), 1)
        pay_order(order, idempotency_key="flow-key")
        self.assertEqual(Payment.objects.filter(idempotency_key="flow-key").count(), 1)

        ship_order(order)
        accept_order(order)
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "completed")
        self.assertEqual(order.payment_status, "paid")
        self.assertTrue(order.history.filter(axis="processing", to_status="completed").exists())

    def test_request_changes_and_invalid_transitions(self):
        order = self.order
        with self.assertRaises(DomainError):
            confirm_offer(order)
        with self.assertRaises(DomainError):
            request_changes(order, "changes")
        match_item(
            order,
            10,
            {
                "status": "matched",
                "supplierName": "Тройник",
                "unitPriceKopecks": 1240000,
            },
        )
        complete_matching(order)
        request_changes(order, "need another supplier")
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "matching")
        self.assertEqual(current_invoice(order).kind, "preliminary")
        with self.assertRaises(DomainError):
            request_changes(order, "no reason")

    def test_cancel_after_payment_refunds(self):
        order = self.order
        match_item(
            order,
            10,
            {
                "status": "matched",
                "supplierName": "Тройник",
                "unitPriceKopecks": 1240000,
            },
        )
        complete_matching(order)
        confirm_offer(order)
        pay_order(order, idempotency_key="cancel-key")
        cancel_order(order, "buyer cancelled")
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "cancelled")
        self.assertEqual(order.payment_status, "refunded")
        self.assertTrue(Payment.objects.filter(status="refunded").exists())

    def test_seed_is_idempotent(self):
        counts = (
            Order.objects.count(),
            Order.objects.get(number="853933").items.count(),
            Order.objects.get(number="853933").invoices.count(),
        )
        call_command("seed_demo")
        order = Order.objects.get(number="853933")
        self.assertEqual(Order.objects.count(), counts[0])
        self.assertEqual(order.items.count(), counts[1])
        self.assertEqual(order.invoices.count(), counts[2])
        self.assertEqual(order.total_kopecks, 13178600)

    def test_cancel_before_payment_keeps_preliminary_invoice(self):
        cancel_order(self.order, "buyer cancelled before payment")
        self.order.refresh_from_db()
        self.assertEqual(self.order.processing_status, "cancelled")
        self.assertEqual(self.order.payment_status, "invoiced_unpaid")
        invoice = current_invoice(self.order)
        self.assertEqual(invoice.kind, "preliminary")
        self.assertEqual(invoice.total_kopecks, 13178600)

    def test_changing_item_after_offer_returns_to_matching(self):
        order = self.order
        match_item(
            order,
            10,
            {
                "status": "matched",
                "supplierName": "Тройник",
                "unitPriceKopecks": 1240000,
            },
        )
        complete_matching(order)
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "offer_ready")
        match_item(order, 10, {"status": "pending"})
        order.refresh_from_db()
        self.assertEqual(order.processing_status, "matching")
        self.assertEqual(order.total_kopecks, 13178600)
        self.assertEqual(current_invoice(order).kind, "preliminary")

    def test_pdf_render(self):
        invoice = current_invoice(self.order)
        self.assertEqual(invoice.snapshot["invoiceNumber"], "DEMO-853933")
        self.assertEqual(invoice.snapshot["matchedCount"], 9)
        self.assertEqual(invoice.snapshot["totalFormatted"], "131 786,00 руб.")
        self.assertTrue(invoice.snapshot["isDemo"])
        self.assertTrue(invoice.snapshot["payer"]["isFictional"])
        pdf = render_invoice_pdf(invoice.snapshot)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertGreater(len(pdf), 1000)
        buffer = BytesIO(pdf)
        self.assertTrue(buffer.read(5).startswith(b"%PDF"))

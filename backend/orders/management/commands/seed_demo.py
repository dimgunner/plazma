import json
import os
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from orders.models import (
    Customer,
    Membership,
    Order,
    OrderItem,
    OrderStatusHistory,
)
from orders.services.workflow import issue_invoice, recalculate_total


class Command(BaseCommand):
    help = "seed demo data for order 853933"

    @transaction.atomic
    def handle(self, *args, **options):
        fixture_path = Path(__file__).resolve().parents[2] / "fixtures" / "order_853933.json"
        data = json.loads(fixture_path.read_text(encoding="utf-8"))
        payer = data["payer"]
        customer, _ = Customer.objects.update_or_create(
            inn=payer["inn"],
            defaults={
                "name": payer["name"],
                "kpp": payer["kpp"],
                "address": payer["address"],
                "email": payer["email"],
                "is_fictional": payer.get("isFictional", True),
                "note": payer.get("note", ""),
            },
        )
        order, created = Order.objects.get_or_create(
            number=data["number"],
            defaults={
                "customer": customer,
                "processing_status": "matching",
                "payment_status": "invoiced_unpaid",
                "currency": data.get("currency", "RUB"),
                "is_demo": True,
            },
        )
        if created:
            for source in data["items"]:
                OrderItem.objects.create(
                    order=order,
                    line_no=source["id"],
                    client_name=source["clientName"],
                    supplier_name=source.get("supplierName"),
                    supplier_sku=source.get("supplierSku"),
                    quantity=source["quantity"],
                    unit=source["unit"],
                    unit_price_kopecks=source.get("unitPriceKopecks"),
                    shipping_eta=source.get("shippingEta"),
                    match_status=source["status"],
                    is_demo=False,
                )
            OrderStatusHistory.objects.create(
                order=order,
                axis="processing",
                from_status="received",
                to_status="matching",
                reason="initial demo state",
            )
            OrderStatusHistory.objects.create(
                order=order,
                axis="payment",
                from_status="not_invoiced",
                to_status="invoiced_unpaid",
                reason="preliminary invoice issued",
            )
            recalculate_total(order)
            issue_invoice(order, kind="preliminary", reason="seed preliminary invoice")
        else:
            recalculate_total(order)

        User = get_user_model()
        buyer, buyer_created = User.objects.get_or_create(username="buyer")
        if buyer_created:
            buyer.set_password(os.environ.get("DEMO_BUYER_PASSWORD", "demo-buyer-password"))
            buyer.save()
        manager, manager_created = User.objects.get_or_create(username="manager")
        if manager_created:
            manager.set_password(os.environ.get("DEMO_MANAGER_PASSWORD", "demo-manager-password"))
            manager.is_staff = True
            manager.is_superuser = True
            manager.save()
        Membership.objects.get_or_create(user=buyer, customer=customer, role="buyer_admin")
        self.stdout.write(
            f"seeded order {order.number}: items={order.items.count()} total={order.total_kopecks} invoices={order.invoices.count()}"
        )

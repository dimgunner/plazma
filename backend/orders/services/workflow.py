from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone

from invoices.pdf import render_invoice_pdf
from orders.constants import PROCESSING_ORDER
from orders.models import Invoice, OrderItem, Payment
from orders.services.money import format_kopecks
from orders.services.status_machine import (
    DomainError,
    transition_payment,
    transition_processing,
)


def recalculate_total(order):
    items = list(order.items.all())
    matched = [item for item in items if item.match_status == "matched" and item.unit_price_kopecks is not None]
    total = sum(item.unit_price_kopecks * item.quantity for item in matched) if matched else None
    if order.total_kopecks != total:
        order.total_kopecks = total
        order.save(update_fields=["total_kopecks", "updated_at"])
    return total


def current_invoice(order):
    if order.processing_status == "cancelled" and order.payment_status == "not_invoiced":
        return None
    return order.invoices.filter(status="issued").order_by("-version", "-id").first()


def build_snapshot(order, invoice_number, kind):
    recalculate_total(order)
    items = list(order.items.all())
    matched = [item for item in items if item.match_status == "matched" and item.unit_price_kopecks is not None]
    pending = [item.line_no for item in items if item.match_status == "pending"]
    payer = order.customer
    snapshot = {
        "orderNumber": order.number,
        "invoiceNumber": invoice_number,
        "kind": kind,
        "currency": order.currency,
        "issuedAt": timezone.now().isoformat(),
        "totalKopecks": order.total_kopecks,
        "totalFormatted": format_kopecks(order.total_kopecks),
        "matchedCount": len(matched),
        "totalCount": len(items),
        "pendingLineNos": pending,
        "isDemo": order.is_demo,
        "payer": {
            "name": payer.name,
            "inn": payer.inn,
            "kpp": payer.kpp,
            "address": payer.address,
            "email": payer.email,
            "isFictional": payer.is_fictional,
            "note": payer.note,
        },
        "items": [
            {
                "id": item.line_no,
                "clientName": item.client_name,
                "supplierName": item.supplier_name,
                "supplierSku": item.supplier_sku,
                "quantity": item.quantity,
                "unit": item.unit,
                "unitPriceKopecks": item.unit_price_kopecks,
                "lineTotalKopecks": item.line_total_kopecks,
                "shippingEta": item.shipping_eta,
                "status": item.match_status,
                "isMock": item.is_demo,
            }
            for item in matched
        ],
    }
    return snapshot


def ensure_invoice_pdf(invoice):
    if invoice.pdf_file and invoice.pdf_file.name:
        try:
            if invoice.pdf_file.storage.exists(invoice.pdf_file.name):
                return invoice
        except Exception:
            pass
    pdf_bytes = render_invoice_pdf(invoice.snapshot)
    filename = f"{invoice.number}-v{invoice.version}.pdf"
    invoice.pdf_file.save(filename, ContentFile(pdf_bytes), save=True)
    return invoice


@transaction.atomic
def issue_invoice(order, kind=None, actor=None, reason="invoice issued"):
    recalculate_total(order)
    items = list(order.items.all())
    pending = [item for item in items if item.match_status == "pending"]
    if kind is None:
        if order.processing_status == "matching" or pending:
            kind = "preliminary"
        else:
            kind = "full"
    if kind == "full" and pending:
        raise DomainError(
            "matching_incomplete",
            "full invoice requires all items to be matched",
            409,
            {"pending": [item.line_no for item in pending]},
        )
    number = f"DEMO-{order.number}"
    last_version = order.invoices.order_by("-version").values_list("version", flat=True).first() or 0
    version = last_version + 1
    order.invoices.filter(status="issued").update(status="superseded")
    snapshot = build_snapshot(order, number, kind)
    invoice = Invoice.objects.create(
        order=order,
        number=number,
        version=version,
        kind=kind,
        status="issued",
        total_kopecks=order.total_kopecks or 0,
        matched_count=snapshot["matchedCount"],
        total_count=snapshot["totalCount"],
        snapshot=snapshot,
        issued_at=timezone.now(),
    )
    pdf_bytes = render_invoice_pdf(snapshot)
    filename = f"{number}-v{version}.pdf"
    invoice.pdf_file.save(filename, ContentFile(pdf_bytes), save=True)
    if order.payment_status == "not_invoiced" and order.processing_status in ("matching", "offer_ready", "confirmed"):
        transition_payment(
            order,
            "invoiced_unpaid",
            actor=actor,
            reason=reason,
            meta={"invoiceId": invoice.id, "invoiceNumber": number, "version": version},
        )
    return invoice


@transaction.atomic
def match_item(order, line_no, payload, actor=None):
    if order.processing_status not in ("received", "matching", "offer_ready"):
        raise DomainError(
            "invalid_status_transition",
            "items can only be matched before confirmation",
            409,
            {"processing": order.processing_status},
        )
    try:
        item = order.items.get(line_no=line_no)
    except OrderItem.DoesNotExist as exc:
        raise DomainError("not_found", "order item not found", 404) from exc

    if order.processing_status == "received":
        transition_processing(order, "matching", actor=actor, reason="matching started")

    status = payload.get("status", "matched")
    if status not in ("pending", "matched", "unavailable"):
        raise DomainError("validation_error", "unsupported item status", 400, {"status": status})

    if status == "matched":
        supplier_name = payload.get("supplierName", item.supplier_name)
        supplier_sku = payload.get("supplierSku", item.supplier_sku)
        unit_price = payload.get("unitPriceKopecks", item.unit_price_kopecks)
        shipping_eta = payload.get("shippingEta", item.shipping_eta)
        if not supplier_name:
            raise DomainError("validation_error", "supplierName is required", 400)
        if unit_price is None or not isinstance(unit_price, int) or unit_price < 0:
            raise DomainError("validation_error", "unitPriceKopecks must be a non-negative integer", 400)
        if "quantity" in payload:
            quantity = payload["quantity"]
            if not isinstance(quantity, int) or quantity < 1:
                raise DomainError("validation_error", "quantity must be a positive integer", 400)
            item.quantity = quantity
        item.supplier_name = supplier_name
        item.supplier_sku = supplier_sku
        item.unit_price_kopecks = unit_price
        item.shipping_eta = shipping_eta
        item.match_status = "matched"
        item.is_demo = bool(payload.get("isMock", item.is_demo))
    elif status == "pending":
        item.supplier_name = None
        item.supplier_sku = None
        item.unit_price_kopecks = None
        item.shipping_eta = None
        item.match_status = "pending"
    else:
        item.supplier_name = payload.get("supplierName", item.supplier_name)
        item.supplier_sku = payload.get("supplierSku", item.supplier_sku)
        item.unit_price_kopecks = None
        item.shipping_eta = None
        item.match_status = "unavailable"

    item.save()
    if order.processing_status == "offer_ready" and item.match_status != "matched":
        transition_processing(order, "matching", actor=actor, reason="item changed after offer")
    recalculate_total(order)
    order.refresh_from_db()
    if order.payment_status in ("invoiced_unpaid", "paid") or current_invoice(order):
        kind = "preliminary" if order.processing_status == "matching" else None
        issue_invoice(order, kind=kind, actor=actor, reason="invoice refreshed after item update")
    return order


@transaction.atomic
def complete_matching(order, actor=None):
    if order.processing_status != "matching":
        raise DomainError(
            "invalid_status_transition",
            "order is not in matching status",
            409,
            {"processing": order.processing_status},
        )
    items = list(order.items.all())
    if not items or any(item.match_status != "matched" for item in items):
        raise DomainError(
            "matching_incomplete",
            "all items must be matched before completing matching",
            409,
            {"pending": [item.line_no for item in items if item.match_status != "matched"]},
        )
    if order.payment_status == "not_invoiced":
        transition_payment(order, "invoiced_unpaid", actor=actor, reason="full invoice issued")
    transition_processing(order, "offer_ready", actor=actor, reason="matching completed")
    issue_invoice(order, kind="full", actor=actor, reason="full offer invoice issued")
    return order


@transaction.atomic
def confirm_offer(order, actor=None):
    if order.processing_status != "offer_ready":
        raise DomainError(
            "invalid_status_transition",
            "order is not ready for confirmation",
            409,
            {"processing": order.processing_status},
        )
    transition_processing(order, "confirmed", actor=actor, reason="offer confirmed by buyer")
    return order


@transaction.atomic
def request_changes(order, reason, actor=None):
    if not reason or not str(reason).strip():
        raise DomainError("reason_required", "reason is required", 400)
    if order.processing_status != "offer_ready":
        raise DomainError(
            "invalid_status_transition",
            "changes can only be requested for an offer",
            409,
            {"processing": order.processing_status},
        )
    transition_processing(order, "matching", actor=actor, reason=str(reason).strip())
    issue_invoice(order, kind="preliminary", actor=actor, reason="preliminary invoice refreshed")
    return order


@transaction.atomic
def pay_order(order, idempotency_key="", actor=None):
    if idempotency_key:
        existing = Payment.objects.filter(idempotency_key=idempotency_key).select_related("invoice").first()
        if existing:
            return order
    if order.processing_status != "confirmed":
        raise DomainError(
            "invalid_status_transition",
            "payment is allowed only for confirmed orders",
            409,
            {"processing": order.processing_status},
        )
    if order.payment_status != "invoiced_unpaid":
        raise DomainError(
            "invalid_status_transition",
            "order has no unpaid invoice",
            409,
            {"payment": order.payment_status},
        )
    invoice = current_invoice(order)
    if invoice is None:
        invoice = issue_invoice(order, kind="full", actor=actor, reason="invoice for payment")
    transition_payment(
        order,
        "paid",
        actor=actor,
        reason="mock payment",
        meta={"invoiceId": invoice.id, "provider": "mock"},
    )
    Payment.objects.create(
        invoice=invoice,
        amount_kopecks=invoice.total_kopecks,
        status="paid",
        provider="mock",
        idempotency_key=idempotency_key or None,
        paid_at=timezone.now(),
    )
    return order


@transaction.atomic
def ship_order(order, actor=None):
    if order.processing_status != "confirmed" or order.payment_status != "paid":
        raise DomainError(
            "invalid_status_transition",
            "shipping requires a confirmed and paid order",
            409,
            {"processing": order.processing_status, "payment": order.payment_status},
        )
    transition_processing(order, "shipped", actor=actor, reason="order shipped")
    return order


@transaction.atomic
def accept_order(order, actor=None):
    if order.processing_status != "shipped" or order.payment_status != "paid":
        raise DomainError(
            "invalid_status_transition",
            "acceptance requires a shipped and paid order",
            409,
            {"processing": order.processing_status, "payment": order.payment_status},
        )
    transition_processing(order, "completed", actor=actor, reason="goods accepted by buyer")
    return order


@transaction.atomic
def cancel_order(order, reason, actor=None):
    if not reason or not str(reason).strip():
        raise DomainError("reason_required", "reason is required", 400)
    if order.processing_status in ("shipped", "completed", "cancelled"):
        raise DomainError(
            "invalid_status_transition",
            "order cannot be cancelled in current status",
            409,
            {"processing": order.processing_status},
        )
    previous_payment = order.payment_status
    transition_processing(order, "cancelled", actor=actor, reason=str(reason).strip())
    if previous_payment == "paid":
        invoice = current_invoice(order)
        refund_key = f"refund-{order.number}-{invoice.id if invoice else 'none'}"
        if not Payment.objects.filter(idempotency_key=refund_key).exists():
            Payment.objects.create(
                invoice=invoice,
                amount_kopecks=invoice.total_kopecks if invoice else (order.total_kopecks or 0),
                status="refunded",
                provider="mock",
                idempotency_key=refund_key,
                paid_at=timezone.now(),
            )
        transition_payment(order, "refunded", actor=actor, reason="refund after cancellation")
    return order


def last_step(order):
    if order.processing_status != "cancelled":
        return order.processing_status
    items = list(order.items.all())
    all_matched = bool(items) and all(item.match_status == "matched" for item in items)
    return "completed" if all_matched else "matching"


def available_actions(order):
    actions = []
    if order.processing_status == "offer_ready":
        actions.extend(["confirm", "request_changes"])
    if order.processing_status == "confirmed" and order.payment_status == "invoiced_unpaid":
        actions.append("pay")
    if order.processing_status == "shipped":
        actions.append("accept")
    if current_invoice(order):
        actions.append("download_invoice")
    return actions


def history_last_steps(order):
    if order.processing_status in PROCESSING_ORDER:
        return order.processing_status
    return last_step(order)

from orders.constants import (
    PAYMENT_LABELS,
    PAYMENT_ORDER,
    PROCESSING_LABELS,
    PROCESSING_NEXT,
    PROCESSING_NOW,
    PROCESSING_ORDER,
    payment_label,
)
from orders.services.money import format_kopecks
from orders.services.workflow import (
    available_actions,
    current_invoice,
    history_last_steps,
)


def serialize_item(item):
    return {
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


def serialize_invoice(order, invoice):
    if invoice is None:
        return {
            "number": f"DEMO-{order.number}",
            "version": None,
            "kind": "none",
            "status": None,
            "available": False,
            "downloadUrl": None,
            "label": "Счёт ещё не выставлен",
            "totalKopecks": None,
            "totalFormatted": format_kopecks(None),
            "matchedCount": 0,
            "totalCount": order.items.count(),
            "issuedAt": None,
        }
    if invoice.kind == "preliminary":
        label = f"Предварительный счёт ({invoice.matched_count} позиций)"
    else:
        label = f"Счёт ({invoice.matched_count} позиций, демо)"
    return {
        "number": invoice.number,
        "version": invoice.version,
        "kind": invoice.kind,
        "status": invoice.status,
        "available": True,
        "downloadUrl": f"/api/v1/orders/{order.number}/invoice.pdf",
        "label": label,
        "totalKopecks": invoice.total_kopecks,
        "totalFormatted": format_kopecks(invoice.total_kopecks),
        "matchedCount": invoice.matched_count,
        "totalCount": invoice.total_count,
        "issuedAt": invoice.issued_at.isoformat() if invoice.issued_at else None,
    }


def serialize_order(order):
    items = list(order.items.all())
    matched = [item for item in items if item.match_status == "matched"]
    pending = [item.line_no for item in items if item.match_status == "pending"]
    invoice = current_invoice(order)
    payer = order.customer
    processing = order.processing_status
    return {
        "number": order.number,
        "processingStatus": processing,
        "processingLabel": PROCESSING_LABELS.get(processing, processing),
        "paymentStatus": order.payment_status,
        "paymentLabel": payment_label(order),
        "processedCount": len(matched),
        "totalCount": len(items),
        "pendingLineNos": pending,
        "totalKopecks": order.total_kopecks,
        "totalFormatted": format_kopecks(order.total_kopecks),
        "currency": order.currency,
        "payer": {
            "name": payer.name,
            "inn": payer.inn,
            "kpp": payer.kpp,
            "address": payer.address,
            "email": payer.email,
            "isFictional": payer.is_fictional,
            "note": payer.note,
        },
        "items": [serialize_item(item) for item in items],
        "invoice": serialize_invoice(order, invoice),
        "availableActions": available_actions(order),
        "lastStep": history_last_steps(order),
        "isDemo": order.is_demo,
        "comment": order.comment,
        "updatedAt": order.updated_at.isoformat() if order.updated_at else None,
    }


def serialize_history(order):
    results = []
    for entry in order.history.select_related("actor").all():
        results.append(
            {
                "id": entry.id,
                "axis": entry.axis,
                "fromStatus": entry.from_status,
                "toStatus": entry.to_status,
                "actor": entry.actor.username if entry.actor else None,
                "reason": entry.reason,
                "meta": entry.meta,
                "createdAt": entry.created_at.isoformat(),
            }
        )
    return results


def serialize_meta():
    return {
        "processing": [
            {
                "code": code,
                "label": PROCESSING_LABELS[code],
                "now": PROCESSING_NOW[code],
                "next": PROCESSING_NEXT[code],
            }
            for code in PROCESSING_ORDER
        ] + [
            {
                "code": "cancelled",
                "label": PROCESSING_LABELS["cancelled"],
                "now": PROCESSING_NOW["cancelled"],
                "next": PROCESSING_NEXT["cancelled"],
            }
        ],
        "payment": [
            {"code": code, "label": PAYMENT_LABELS[code]}
            for code in PAYMENT_ORDER
        ],
    }

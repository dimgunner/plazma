from orders.constants import (
    PAYMENT_TRANSITIONS,
    PROCESSING_TRANSITIONS,
    is_valid_state,
)
from orders.models import OrderStatusHistory


class DomainError(Exception):
    def __init__(self, code, message, status_code=409, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}


def _create_history(order, axis, from_status, to_status, actor=None, reason="", meta=None):
    OrderStatusHistory.objects.create(
        order=order,
        axis=axis,
        from_status=from_status or "",
        to_status=to_status,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        reason=reason or "",
        meta=meta or {},
    )


def transition_processing(order, to_status, actor=None, reason="", meta=None):
    current = order.processing_status
    if current == to_status:
        return order
    allowed = PROCESSING_TRANSITIONS.get(current, set())
    if to_status not in allowed:
        raise DomainError(
            "invalid_status_transition",
            f"processing transition {current} -> {to_status} is not allowed",
            409,
            {"axis": "processing", "from": current, "to": to_status},
        )
    if not is_valid_state(to_status, order.payment_status):
        raise DomainError(
            "invalid_status_combination",
            f"state {to_status}:{order.payment_status} is not allowed",
            409,
            {"processing": to_status, "payment": order.payment_status},
        )
    order.processing_status = to_status
    order.save(update_fields=["processing_status", "updated_at"])
    _create_history(order, "processing", current, to_status, actor, reason, meta)
    return order


def transition_payment(order, to_status, actor=None, reason="", meta=None):
    current = order.payment_status
    if current == to_status:
        return order
    allowed = PAYMENT_TRANSITIONS.get(current, set())
    if to_status not in allowed:
        raise DomainError(
            "invalid_status_transition",
            f"payment transition {current} -> {to_status} is not allowed",
            409,
            {"axis": "payment", "from": current, "to": to_status},
        )
    if not is_valid_state(order.processing_status, to_status):
        raise DomainError(
            "invalid_status_combination",
            f"state {order.processing_status}:{to_status} is not allowed",
            409,
            {"processing": order.processing_status, "payment": to_status},
        )
    order.payment_status = to_status
    order.save(update_fields=["payment_status", "updated_at"])
    _create_history(order, "payment", current, to_status, actor, reason, meta)
    return order

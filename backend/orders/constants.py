PROCESSING_ORDER = [
    "received",
    "matching",
    "offer_ready",
    "confirmed",
    "shipped",
    "completed",
]

PROCESSING_LABELS = {
    "received": "Заявка получена",
    "matching": "Подбираем товары",
    "offer_ready": "Предложение готово — проверьте",
    "confirmed": "Подтверждено — готовим к отгрузке",
    "shipped": "Отгружено",
    "completed": "Завершено",
    "cancelled": "Отменено",
}

PROCESSING_NOW = {
    "received": "Заявка принята в работу",
    "matching": "Подбираем товары поставщиков",
    "offer_ready": "Все позиции подобраны, предложение готово",
    "confirmed": "Заявка подтверждена, готовим к отгрузке",
    "shipped": "Заказ передан в доставку",
    "completed": "Заказ доставлен, заявка закрыта",
    "cancelled": "Заявка отменена",
}

PROCESSING_NEXT = {
    "received": "Менеджер приступит к подбору товаров",
    "matching": "После подбора всех позиций пришлём предложение и обновим счёт",
    "offer_ready": "Подтвердите предложение или запросите изменения",
    "confirmed": "Оплатите счёт, если ещё не оплатили",
    "shipped": "Примите товар при доставке",
    "completed": "Действий не требуется",
    "cancelled": "Действий не требуется",
}

PAYMENT_ORDER = [
    "not_invoiced",
    "invoiced_unpaid",
    "paid",
    "refunded",
]

PAYMENT_LABELS = {
    "not_invoiced": "Счёт ещё не выставлен",
    "invoiced_unpaid": "Счёт выставлен, не оплачен",
    "paid": "Оплачено",
    "refunded": "Возврат оформлен",
}

PAYMENT_TRANSITIONS = {
    "not_invoiced": {"invoiced_unpaid"},
    "invoiced_unpaid": {"paid"},
    "paid": {"refunded"},
    "refunded": set(),
}

PROCESSING_TRANSITIONS = {
    "received": {"matching", "cancelled"},
    "matching": {"offer_ready", "cancelled"},
    "offer_ready": {"confirmed", "matching", "cancelled"},
    "confirmed": {"shipped", "cancelled"},
    "shipped": {"completed"},
    "completed": set(),
    "cancelled": set(),
}

VALID_STATES = {
    ("received", "not_invoiced"),
    ("matching", "not_invoiced"),
    ("matching", "invoiced_unpaid"),
    ("offer_ready", "invoiced_unpaid"),
    ("confirmed", "invoiced_unpaid"),
    ("confirmed", "paid"),
    ("shipped", "paid"),
    ("completed", "paid"),
    ("cancelled", "not_invoiced"),
    ("cancelled", "invoiced_unpaid"),
    ("cancelled", "paid"),
    ("cancelled", "refunded"),
}

ITEM_STATUSES = ["pending", "matched", "unavailable"]


def is_valid_state(processing_status, payment_status):
    return (processing_status, payment_status) in VALID_STATES


def payment_label(order):
    if order.payment_status == "invoiced_unpaid" and order.processing_status == "matching":
        return "Предварительный счёт сформирован"
    return PAYMENT_LABELS.get(order.payment_status, "Статус оплаты не указан")

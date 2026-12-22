/* Statuses and transitions. */
window.PROCESSING = {
  received: {
    label: "Заявка получена",
    now: "Заявка принята в работу",
    next: "Менеджер приступит к подбору товаров",
    action: "Не требуется",
    transitions: ["matching", "cancelled"]
  },
  matching: {
    label: "Подбираем товары",
    now: "Подбираем товары поставщиков",
    next: "После подбора всех позиций пришлём предложение и обновим счёт",
    action: "Не требуется, оплата — после подтверждения",
    transitions: ["offer_ready", "cancelled"]
  },
  offer_ready: {
    label: "Предложение готово — проверьте",
    now: "Все позиции подобраны, предложение готово",
    next: "Подтвердите предложение или запросите изменения",
    action: "Подтвердить или запросить изменения",
    transitions: ["confirmed", "matching", "cancelled"]
  },
  confirmed: {
    label: "Подтверждено — готовим к отгрузке",
    now: "Заявка подтверждена, готовим к отгрузке",
    next: "Оплатите счёт, если ещё не оплатили",
    action: "Оплатить счёт",
    transitions: ["shipped", "cancelled"]
  },
  shipped: {
    label: "Отгружено",
    now: "Заказ передан в доставку",
    next: "Примите товар при доставке",
    action: "Принять товар",
    transitions: ["completed"]
  },
  completed: {
    label: "Завершено",
    now: "Заказ доставлен, заявка закрыта",
    next: "Действий не требуется",
    action: "Не требуется",
    transitions: []
  },
  cancelled: {
    label: "Отменено",
    now: "Заявка отменена",
    next: "Действий не требуется",
    action: "Не требуется",
    transitions: []
  }
};

window.PAYMENT = {
  not_invoiced: { label: "Счёт ещё не выставлен" },
  invoiced_unpaid: { label: "Счёт выставлен, не оплачен" },
  paid: { label: "Оплачено" },
  refunded: { label: "Возврат оформлен" }
};

window.STATUS_ORDER = [
  "received",
  "matching",
  "offer_ready",
  "confirmed",
  "shipped",
  "completed"
];

window.STATE_MATRIX = new Set([
  "received:not_invoiced",
  "matching:not_invoiced",
  "matching:invoiced_unpaid",
  "offer_ready:invoiced_unpaid",
  "confirmed:invoiced_unpaid",
  "confirmed:paid",
  "shipped:paid",
  "completed:paid",
  "cancelled:not_invoiced",
  "cancelled:invoiced_unpaid",
  "cancelled:paid",
  "cancelled:refunded"
]);

window.isValidState = function (processing, payment) {
  return window.STATE_MATRIX.has(`${processing}:${payment}`);
};

window.paymentLabel = function (order) {
  const payment = order._payment || order.paymentStatus;
  if (payment === "invoiced_unpaid" && order._processing === "matching") {
    return "Предварительный счёт сформирован";
  }
  return (window.PAYMENT[payment] || {}).label || "Статус оплаты не указан";
};

window.actionFor = function (order) {
  const processing = order._processing;
  const payment = order._payment || order.paymentStatus;

  if (processing === "offer_ready") {
    return {
      type: "offer",
      title: "Проверьте предложение",
      text: "Подтвердите заявку или запросите изменения — статус оплаты не изменится автоматически.",
      primary: "Подтвердить предложение",
      secondary: "Запросить изменения"
    };
  }

  if (processing === "confirmed" && payment === "invoiced_unpaid") {
    return {
      type: "pay",
      title: "Оплатите счёт",
      text: "Счёт выставлен и ожидает оплаты. Это демонстрационный прототип: реальная оплата не производится.",
      primary: "Оплатить счёт"
    };
  }

  if (processing === "shipped") {
    return {
      type: "accept",
      title: "Примите товар",
      text: "Заказ передан в доставку. После приёмки заявка будет завершена.",
      primary: "Принять товар"
    };
  }

  return {
    type: "none",
    title: "Действий не требуется",
    text: "Мы сообщим о следующем шаге."
  };
};

window.stepIndex = function (processing) {
  return window.STATUS_ORDER.indexOf(processing);
};

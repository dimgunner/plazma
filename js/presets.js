/* Демонстрационные состояния. Строятся только из BASE_ORDER. */
window.PRESETS = [
  {
    key: "received",
    label: "Только принята",
    processing: "received",
    payment: "not_invoiced",
    matchCount: 0,
    lastStep: "received",
    invoiceMode: "none",
    invoiceLabel: "Счёт ещё не выставлен"
  },
  {
    key: "matching",
    label: "Подбор 9/10",
    processing: "matching",
    payment: "invoiced_unpaid",
    matchCount: 9,
    lastStep: "matching",
    invoiceMode: "preliminary",
    invoiceLabel: "Предварительный счёт (9 позиций)"
  },
  {
    key: "cancelled_before",
    label: "Отменено до оплаты",
    processing: "cancelled",
    payment: "not_invoiced",
    matchCount: 9,
    lastStep: "matching",
    invoiceMode: "none",
    invoiceLabel: "Счёт не выставлялся"
  },
  {
    key: "offer_ready",
    label: "Все 10/10 — проверьте",
    processing: "offer_ready",
    payment: "invoiced_unpaid",
    matchCount: 10,
    lastStep: "offer_ready",
    invoiceMode: "full",
    invoiceLabel: "Счёт (10 позиций, демо)"
  },
  {
    key: "confirmed",
    label: "Подтверждено — оплатите",
    processing: "confirmed",
    payment: "invoiced_unpaid",
    matchCount: 10,
    lastStep: "confirmed",
    invoiceMode: "full",
    invoiceLabel: "Счёт (10 позиций, демо)"
  },
  {
    key: "shipped",
    label: "Оплачено — в отгрузке",
    processing: "shipped",
    payment: "paid",
    matchCount: 10,
    lastStep: "shipped",
    invoiceMode: "full",
    invoiceLabel: "Счёт (10 позиций, демо)"
  },
  {
    key: "completed",
    label: "Завершено",
    processing: "completed",
    payment: "paid",
    matchCount: 10,
    lastStep: "completed",
    invoiceMode: "full",
    invoiceLabel: "Счёт (10 позиций, демо)"
  },
  {
    key: "cancelled_after",
    label: "Отменено после оплаты (возврат)",
    processing: "cancelled",
    payment: "refunded",
    matchCount: 10,
    lastStep: "completed",
    invoiceMode: "full",
    invoiceLabel: "Счёт (10 позиций, демо)"
  }
];

window.DEFAULT_PRESET = "matching";

window.availablePresets = function () {
  if (window.FULL_INVOICE.mode === "none") {
    return window.PRESETS.filter(p => ["received", "matching", "cancelled_before"].includes(p.key));
  }
  return window.PRESETS.slice();
};

window.toPending = function (item) {
  return {
    ...item,
    supplierName: null,
    supplierSku: null,
    unitPriceKopecks: null,
    lineTotalKopecks: null,
    shippingEta: null,
    status: "pending"
  };
};

function buildOrder(config) {
  const order = structuredClone(window.BASE_ORDER);
  const item10 = order.items.find(i => i.id === 10);

  if (config.matchCount === 0) {
    order.items = order.items.map(window.toPending);
  } else if (config.matchCount === 9) {
    if (item10) Object.assign(item10, window.toPending(item10));
  } else if (config.matchCount === 10) {
    if (item10) Object.assign(item10, window.MOCK_MATCH_10);
  }

  const matched = order.items.filter(i => i.status === "matched");
  order.processedCount = matched.length;
  order.totalCount = order.items.length;
  order.totalKopecks = matched.length
    ? matched.reduce((sum, i) => sum + i.lineTotalKopecks, 0)
    : null;

  order._preset = config.presetKey || null;
  order._processing = config.processing;
  order._payment = config.payment;
  order.paymentStatus = config.payment;
  order._lastStep = config.lastStep;
  order._invoiceMode = config.invoiceMode;
  order._invoiceLabel = config.invoiceLabel;

  return order;
}

window.applyPreset = function (key) {
  const available = window.availablePresets();
  const preset = available.find(p => p.key === key)
    || available.find(p => p.key === window.DEFAULT_PRESET)
    || available[0];

  return buildOrder({ ...preset, presetKey: preset.key });
};

window.applyState = function (processing, payment) {
  if (!window.isValidState(processing, payment)) {
    return null;
  }

  const matchingPreset = window.availablePresets().find(
    p => p.processing === processing && p.payment === payment
  );
  if (matchingPreset) {
    return window.applyPreset(matchingPreset.key);
  }

  let matchCount = 9;
  if (processing === "received") matchCount = 0;
  else if (processing === "matching") matchCount = 9;
  else if (["offer_ready", "confirmed", "shipped", "completed"].includes(processing)) matchCount = 10;
  else if (processing === "cancelled") matchCount = ["paid", "refunded"].includes(payment) ? 10 : 9;

  if (matchCount === 10 && window.FULL_INVOICE.mode === "none") {
    return null;
  }

  let invoiceMode = "none";
  if (processing === "matching") invoiceMode = "preliminary";
  else if (matchCount === 10) invoiceMode = "full";

  let lastStep = processing;
  if (processing === "cancelled") {
    lastStep = matchCount === 10 ? "completed" : "matching";
  }

  const invoiceLabel = invoiceMode === "preliminary"
    ? "Предварительный счёт (9 позиций)"
    : invoiceMode === "full"
      ? "Счёт (10 позиций, демо)"
      : processing === "cancelled"
        ? "Счёт не выставлялся"
        : "Счёт ещё не выставлен";

  return buildOrder({
    presetKey: null,
    processing,
    payment,
    matchCount,
    lastStep,
    invoiceMode,
    invoiceLabel
  });
};

window.getPreset = function (key) {
  return window.availablePresets().find(p => p.key === key);
};

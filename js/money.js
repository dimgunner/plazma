/* Money: integer kopecks, formatted like in the demo PDF. */
window.Money = {
  format(kopecks) {
    if (kopecks == null) return "—";
    const value = new Intl.NumberFormat("ru-RU", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }).format(kopecks / 100).replace(/[\u00A0\u202F]/g, " ");
    return `${value} руб.`;
  },

  lineTotal(item) {
    if (item.unitPriceKopecks == null) return null;
    return item.unitPriceKopecks * item.quantity;
  },

  validate(order) {
    const issues = [];
    let sum = 0;

    for (const item of order.items) {
      if (item.status !== "matched") continue;
      const calculated = this.lineTotal(item);
      if (calculated !== item.lineTotalKopecks) {
        issues.push(`lineTotal mismatch: item ${item.id}`);
      }
      sum += calculated;
    }

    if (order.totalKopecks != null && sum !== order.totalKopecks) {
      issues.push(`total mismatch: ${sum} !== ${order.totalKopecks}`);
    }

    if (issues.length) {
      console.warn("[Money.validate]", issues);
    }

    return { sum, issues };
  }
};

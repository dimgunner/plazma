(function () {
  const { createApp, ref, computed, watch, toRaw, onMounted } = Vue;

  function initialOrder() {
    const params = new URLSearchParams(window.location.search);
    const presetKey = params.get("preset");

    if (presetKey && window.getPreset(presetKey)) {
      return window.applyPreset(presetKey);
    }

    const processing = params.get("processing");
    const payment = params.get("payment");
    if (processing && payment && window.isValidState(processing, payment)) {
      const custom = window.applyState(processing, payment);
      if (custom) return custom;
    }

    return window.applyPreset(window.DEFAULT_PRESET);
  }

  function liveConfig() {
    const params = new URLSearchParams(window.location.search);
    return {
      enabled: params.get("mode") === "live",
      orderNumber: params.get("order") || "853933"
    };
  }

  function emptyLiveOrder(number) {
    return {
      number,
      payer: {
        name: "Загрузка…",
        inn: "-",
        kpp: "-",
        address: "-",
        email: "-"
      },
      invoice: {
        number: `DEMO-${number}`,
        note: "Демо-счёт. Не для реальных платежей."
      },
      items: [],
      processedCount: 0,
      totalCount: 0,
      currency: "RUB",
      totalKopecks: null,
      _preset: null,
      _processing: "matching",
      _payment: "not_invoiced",
      _lastStep: "matching",
      _invoiceMode: "none",
      _invoiceLabel: "Загрузка счёта",
      _invoiceUrl: null,
      _live: true
    };
  }

  function mapApiOrder(data) {
    const items = (data.items || []).map(item => ({
      id: item.id,
      clientName: item.clientName,
      supplierName: item.supplierName,
      supplierSku: item.supplierSku,
      quantity: item.quantity,
      unit: item.unit,
      unitPriceKopecks: item.unitPriceKopecks,
      lineTotalKopecks: item.lineTotalKopecks,
      shippingEta: item.shippingEta,
      status: item.status,
      isMock: !!item.isMock
    }));
    const invoice = data.invoice || {};
    const available = !!invoice.available;
    const kind = available ? invoice.kind : "none";
    return {
      number: data.number,
      payer: data.payer || {},
      invoice: {
        number: invoice.number || `DEMO-${data.number}`,
        filename: available
          ? `invoice-${invoice.number}${invoice.kind === "full" ? "-full" : ""}.pdf`
          : "invoice-demo.pdf",
        url: invoice.downloadUrl || null,
        note: "Демо-счёт. Не для реальных платежей."
      },
      items,
      processedCount: data.processedCount,
      totalCount: data.totalCount,
      currency: data.currency,
      totalKopecks: data.totalKopecks,
      _preset: null,
      _processing: data.processingStatus,
      _payment: data.paymentStatus,
      _lastStep: data.lastStep || data.processingStatus,
      _invoiceMode: kind,
      _invoiceLabel: invoice.label || "Счёт ещё не выставлен",
      _invoiceUrl: invoice.downloadUrl || null,
      _live: true
    };
  }

  async function apiRequest(url, options) {
    const requestOptions = Object.assign(
      { credentials: "same-origin", headers: {} },
      options || {}
    );
    if (requestOptions.body && !requestOptions.headers["Content-Type"]) {
      requestOptions.headers["Content-Type"] = "application/json";
    }
    const response = await fetch(url, requestOptions);
    let data = null;
    try {
      data = await response.json();
    } catch (error) {
      data = null;
    }
    if (!response.ok) {
      const message = data && data.message ? data.message : `Ошибка API (${response.status})`;
      const error = new Error(message);
      error.code = data && data.code;
      throw error;
    }
    return data;
  }

  const App = {
    setup() {
      const config = liveConfig();
      const liveMode = ref(config.enabled);
      const liveOrderNumber = ref(config.orderNumber);
      const liveLoading = ref(config.enabled);
      const liveError = ref("");
      const history = ref([]);
      const order = ref(config.enabled
        ? emptyLiveOrder(config.orderNumber)
        : initialOrder());
      const activeTab = ref("all");
      const search = ref("");
      const previewOpen = ref(false);
      const advancedProcessing = ref(order.value._processing);
      const advancedPayment = ref(order.value._payment);

      const available = computed(() => window.availablePresets());
      const presetOptions = computed(() => {
        const options = [];
        if (!order.value._preset) {
          options.push({ label: "Текущее состояние", value: "__current__", disable: true });
        }
        return options.concat(
          available.value.map(preset => ({ label: preset.label, value: preset.key }))
        );
      });
      const processing = computed(() => window.PROCESSING[order.value._processing]);
      const paymentText = computed(() => window.paymentLabel(order.value));
      const action = computed(() => window.actionFor(order.value));
      const isCancelled = computed(() => order.value._processing === "cancelled");

      const matchedCount = computed(() =>
        order.value.items.filter(i => i.status === "matched").length
      );
      const pendingCount = computed(() =>
        order.value.items.filter(i => i.status === "pending").length
      );
      const pendingIds = computed(() =>
        order.value.items.filter(i => i.status === "pending").map(i => i.id).join(", ")
      );

      const tabs = computed(() => [
        { key: "all", label: "Все", count: order.value.items.length },
        { key: "matched", label: "Подобранные", count: matchedCount.value },
        { key: "pending", label: "Ожидают", count: pendingCount.value }
      ]);

      const filteredItems = computed(() => {
        const query = search.value.trim().toLowerCase();
        return order.value.items.filter(item => {
          if (activeTab.value === "matched" && item.status !== "matched") return false;
          if (activeTab.value === "pending" && item.status !== "pending") return false;
          if (!query) return true;
          return [item.clientName, item.supplierName, item.supplierSku]
            .filter(Boolean)
            .some(value => value.toLowerCase().includes(query));
        });
      });

      const totalText = computed(() => window.Money.format(order.value.totalKopecks));
      const totalLabel = computed(() => pendingCount.value && matchedCount.value ? "Предварительный итог" : "Итого");
      const totalNote = computed(() => {
        if (!matchedCount.value) return "Итог появится после подбора";
        if (pendingCount.value) return `Итог по ${matchedCount.value} из ${order.value.totalCount} позиций`;
        return "Все позиции учтены";
      });

      const pendingSummary = computed(() => {
        if (pendingCount.value === 1) {
          return `Позиция ${pendingIds.value} не включена в итог - ожидает подбора. Итог может измениться.`;
        }
        if (pendingCount.value > 1) {
          return `Позиции ${pendingIds.value} не включены в итог - ожидают подбора. Итог может измениться.`;
        }
        return "";
      });

      const pendingInvoiceNote = computed(() => {
        if (!pendingCount.value) return "";
        const matched = matchedCount.value === 1
          ? "включена 1 подобранная позиция"
          : `включены ${matchedCount.value} подобранных позиций`;
        if (pendingCount.value === 1) {
          return `В предварительный счёт ${matched}. Позиция ${pendingIds.value} появится после подбора.`;
        }
        return `В предварительный счёт ${matched}. Позиции ${pendingIds.value} появятся после подбора.`;
      });

      const steps = computed(() => window.STATUS_ORDER.map(key => ({
        key,
        label: window.PROCESSING[key].label
      })));

      const processingOptions = computed(() => Object.entries(window.PROCESSING)
        .map(([value, item]) => ({ value, label: item.label })));

      const paymentOptions = computed(() => Object.entries(window.PAYMENT)
        .map(([value, item]) => ({ value, label: item.label })));

      const invoice = computed(() => {
        if (order.value._live) {
          if (!order.value._invoiceUrl || order.value._invoiceMode === "none") {
            return {
              available: false,
              href: null,
              filename: null,
              kind: "none",
              label: order.value._invoiceLabel || "Счёт ещё не выставлен"
            };
          }
          return {
            available: true,
            href: order.value._invoiceUrl,
            filename: order.value.invoice.filename,
            kind: "api",
            label: order.value._invoiceLabel
          };
        }

        const mode = order.value._invoiceMode;
        if (mode === "none") {
          return {
            available: false,
            href: null,
            filename: null,
            kind: "none",
            label: order.value._invoiceLabel
          };
        }

        if (mode === "preliminary") {
          return {
            available: true,
            href: "./data/invoice-demo.pdf",
            filename: "invoice-DEMO-853933.pdf",
            kind: "static",
            label: order.value._invoiceLabel
          };
        }

        if (mode === "full") {
          if (window.FULL_INVOICE.mode === "static") {
            return {
              available: true,
              href: window.FULL_INVOICE.url,
              filename: "invoice-DEMO-853933-full.pdf",
              kind: "static",
              label: order.value._invoiceLabel
            };
          }
          if (window.FULL_INVOICE.mode === "generated" && window.InvoicePdf) {
            return {
              available: true,
              href: null,
              filename: "invoice-DEMO-853933-full.pdf",
              kind: "generated",
              label: order.value._invoiceLabel
            };
          }
        }

        return {
          available: false,
          href: null,
          filename: null,
          kind: "none",
          label: "Полный счёт недоступен"
        };
      });

      function stepState(index) {
        const current = window.stepIndex(isCancelled.value
          ? order.value._lastStep
          : order.value._processing);

        if (isCancelled.value) {
          return index <= current ? "done" : "future";
        }
        if (index < current) return "done";
        if (index === current) return "active";
        return "future";
      }

      function stepClass(index) {
        return `step--${stepState(index)}`;
      }

      function money(value) {
        return window.Money.format(value);
      }

      function updateUrl() {
        const params = new URLSearchParams();
        if (order.value._preset) {
          params.set("preset", order.value._preset);
        } else {
          params.set("processing", order.value._processing);
          params.set("payment", order.value._payment);
        }
        window.history.replaceState(null, "", `${window.location.pathname}?${params.toString()}`);
      }

      function syncAdvanced() {
        advancedProcessing.value = order.value._processing;
        advancedPayment.value = order.value._payment;
      }

      function notify(message, type) {
        Quasar.Notify.create({
          message,
          type: type || "info",
          position: "top",
          timeout: 2600
        });
      }

      function commit(nextOrder) {
        order.value = nextOrder;
        syncAdvanced();
        updateUrl();
        window.Money.validate(order.value);
      }

      function orderApiUrl(suffix) {
        return `/api/v1/orders/${encodeURIComponent(liveOrderNumber.value)}/${suffix || ""}`;
      }

      async function loadHistory() {
        if (!liveMode.value) return;
        try {
          const data = await apiRequest(orderApiUrl("history/"));
          history.value = Array.isArray(data) ? data : (data && data.results) || [];
        } catch (error) {
          history.value = [];
        }
      }

      async function applyLiveOrder(data) {
        order.value = mapApiOrder(data);
        syncAdvanced();
        window.Money.validate(order.value);
      }

      async function refreshLive() {
        if (!liveMode.value) return;
        liveLoading.value = true;
        try {
          const data = await apiRequest(orderApiUrl());
          await applyLiveOrder(data);
          liveError.value = "";
          await loadHistory();
        } catch (error) {
          liveError.value = error.message || "Не удалось загрузить заявку из API";
          notify(liveError.value, "negative");
        } finally {
          liveLoading.value = false;
        }
      }

      async function liveAction(path, body, successMessage, extraHeaders) {
        if (!liveMode.value) return;
        liveLoading.value = true;
        try {
          const headers = Object.assign({}, extraHeaders || {});
          const options = { method: "POST", headers };
          if (body !== undefined) {
            options.body = JSON.stringify(body);
          }
          const data = await apiRequest(orderApiUrl(path), options);
          await applyLiveOrder(data);
          await loadHistory();
          notify(successMessage);
        } catch (error) {
          notify(error.message || "Не удалось выполнить действие", "negative");
        } finally {
          liveLoading.value = false;
        }
      }

      function selectPreset(key) {
        if (liveMode.value) {
          notify("В live-режиме демо-состояния недоступны.", "info");
          return;
        }
        if (!key || key === "__current__") return;
        activeTab.value = "all";
        search.value = "";
        commit(window.applyPreset(key));
      }

      function onPresetSelect(key) {
        selectPreset(key);
      }

      function resetDemo() {
        if (liveMode.value) {
          refreshLive();
          return;
        }
        selectPreset(window.DEFAULT_PRESET);
        notify("Демо сброшено к состоянию «Подбор 9/10».");
      }

      function applyAdvanced() {
        if (liveMode.value) {
          notify("В live-режиме статусы меняются только через API.", "info");
          syncAdvanced();
          return;
        }
        const next = window.applyState(advancedProcessing.value, advancedPayment.value);
        if (!next) {
          notify("Такая комбинация статусов недоступна в этом прототипе.", "warning");
          syncAdvanced();
          return;
        }
        commit(next);
      }

      function confirmOffer() {
        if (liveMode.value) {
          liveAction("confirm/", undefined, "Предложение подтверждено. Теперь можно оплатить счёт.");
          return;
        }
        const next = structuredClone(toRaw(order.value));
        next._processing = "confirmed";
        next._preset = "confirmed";
        next._lastStep = "confirmed";
        next._payment = "invoiced_unpaid";
        next.paymentStatus = "invoiced_unpaid";
        next._invoiceMode = "full";
        next._invoiceLabel = "Счёт (10 позиций, демо)";
        commit(next);
        notify("Предложение подтверждено. Теперь можно оплатить счёт.");
      }

      function requestChanges() {
        if (liveMode.value) {
          liveAction(
            "request-changes/",
            { reason: "Запрос изменений из кабинета покупателя" },
            "Запрос изменений отправлен менеджеру. Заявка вернулась в подбор."
          );
          return;
        }
        commit(window.applyPreset("matching"));
        notify("Запрос изменений отправлен менеджеру. Заявка вернулась в подбор.");
      }

      function pay() {
        if (liveMode.value) {
          const key = window.crypto && window.crypto.randomUUID
            ? window.crypto.randomUUID()
            : String(Date.now());
          liveAction(
            "pay/",
            undefined,
            "Демо: оплата отмечена. Реальная оплата не производится.",
            { "Idempotency-Key": key }
          );
          return;
        }
        const next = structuredClone(toRaw(order.value));
        next._payment = "paid";
        next.paymentStatus = "paid";
        next._preset = null;
        commit(next);
        notify("Демо: оплата отмечена. Реальная оплата не производится.");
      }

      function accept() {
        if (liveMode.value) {
          liveAction("accept/", undefined, "Демо: товар принят, заявка завершена.");
          return;
        }
        commit(window.applyPreset("completed"));
        notify("Демо: товар принят, заявка завершена.");
      }

      function primaryAction() {
        if (action.value.type === "offer") confirmOffer();
        else if (action.value.type === "pay") pay();
        else if (action.value.type === "accept") accept();
      }

      function downloadInvoice() {
        if (!invoice.value.available) return;

        if (invoice.value.kind === "generated" && window.InvoicePdf) {
          const ok = window.InvoicePdf.download(order.value);
          if (!ok) notify("Не удалось сформировать PDF из данных.", "negative");
          return;
        }

        const href = invoice.value.href;
        if (!href) return;

        if (/iPad|iPhone|iPod/.test(navigator.userAgent)) {
          window.open(href, "_blank", "noopener");
          return;
        }

        const link = document.createElement("a");
        link.href = href;
        link.download = invoice.value.filename || "invoice-DEMO-853933.pdf";
        document.body.appendChild(link);
        link.click();
        link.remove();
      }

      function openPreview() {
        if (!invoice.value.available) return;
        if (invoice.value.kind === "generated") {
          notify("Предпросмотр доступен для статического PDF.", "info");
          return;
        }
        previewOpen.value = true;
      }

      function printInvoice() {
        if (!invoice.value.available) return;
        window.print();
      }

      function formatHistoryTime(value) {
        if (!value) return "";
        const date = new Date(value);
        if (Number.isNaN(date.getTime())) return value;
        return date.toLocaleString("ru-RU", {
          day: "2-digit",
          month: "2-digit",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit"
        });
      }

      function historyStatusLabel(entry, code) {
        if (!code) return "-";
        if (entry.axis === "processing") {
          return (window.PROCESSING[code] || {}).label || code;
        }
        return (window.PAYMENT[code] || {}).label || code;
      }

      onMounted(() => {
        if (liveMode.value) refreshLive();
      });

      watch(order, value => window.Money.validate(value), { deep: true });
      window.Money.validate(order.value);

      return {
        order,
        activeTab,
        search,
        previewOpen,
        advancedProcessing,
        advancedPayment,
        liveMode,
        liveLoading,
        liveError,
        history,
        available,
        presetOptions,
        processing,
        paymentText,
        action,
        isCancelled,
        matchedCount,
        pendingCount,
        pendingIds,
        tabs,
        filteredItems,
        totalText,
        totalLabel,
        totalNote,
        pendingSummary,
        pendingInvoiceNote,
        steps,
        processingOptions,
        paymentOptions,
        invoice,
        stepState,
        stepClass,
        money,
        refreshLive,
        formatHistoryTime,
        historyStatusLabel,
        selectPreset,
        onPresetSelect,
        resetDemo,
        applyAdvanced,
        primaryAction,
        requestChanges,
        downloadInvoice,
        openPreview,
        printInvoice
      };
    },

    template: `
<div class="app">
  <div class="demo-strip">
    <div class="demo-strip__left">
      <span class="demo-dot"></span>
      {{ liveMode ? 'Live API' : 'Демо-данные' }}
    </div>
    <button class="link-btn" type="button" @click="resetDemo">{{ liveMode ? 'Обновить' : 'Сбросить' }}</button>
  </div>

  <main class="page">
    <header class="topbar">
      <div class="brand">
        <span class="brand__mark">P</span>
        <span class="brand__text">
          <strong>plazma</strong>
          <small>кабинет покупателя</small>
        </span>
      </div>
      <q-select
        v-if="!liveMode"
        class="topbar__demo"
        :model-value="order._preset || '__current__'"
        :options="presetOptions"
        label="Демо-состояния"
        outlined
        rounded
        dense
        emit-value
        map-options
        hide-bottom-space
        popup-content-class="topbar__demo-menu"
        @update:model-value="onPresetSelect"
      />
      <span v-else class="topbar__live muted">Live API · заявка {{ order.number }}</span>
    </header>

    <section class="hero">
      <div class="hero__main">
        <div class="eyebrow">Заявка №</div>
        <div class="hero__number" data-testid="order-number">{{ order.number }}</div>
        <div class="chips">
          <span class="chip chip--status" data-testid="processing-status">{{ processing.label }}</span>
          <span class="chip chip--payment" data-testid="payment-status">{{ paymentText }}</span>
        </div>
        <p class="hero__note">{{ processing.now }}</p>
      </div>

      <div class="hero__summary">
        <div class="summary__label">{{ totalLabel }}</div>
        <div class="summary__total" data-testid="total">{{ totalText }}</div>
        <div class="summary__meta">{{ matchedCount }} из {{ order.totalCount }} позиций</div>
        <div class="summary__note">{{ totalNote }}</div>
        <button
          class="btn btn--primary btn--wide"
          type="button"
          :disabled="!invoice.available"
          @click="downloadInvoice"
          data-testid="invoice-download"
        >
          <span class="material-icons">download</span>
          Скачать счёт
        </button>
        <div class="summary__hint">{{ invoice.label }}</div>
      </div>
    </section>

    <section v-if="action.type !== 'none'" class="action">
      <div class="action__icon material-icons">
        {{ action.type === 'offer' ? 'fact_check' : action.type === 'pay' ? 'payments' : 'local_shipping' }}
      </div>
      <div class="action__body">
        <h2>{{ action.title }}</h2>
        <p>{{ action.text }}</p>
      </div>
      <div class="action__buttons">
        <button class="btn btn--primary" type="button" :disabled="liveLoading" @click="primaryAction">{{ action.primary }}</button>
        <button v-if="action.secondary" class="btn btn--ghost" type="button" :disabled="liveLoading" @click="requestChanges">{{ action.secondary }}</button>
      </div>
    </section>

    <section class="grid grid--two">
      <div class="card">
        <div class="card__head">
          <h2>Ход обработки</h2>
          <span class="muted">{{ isCancelled ? 'Остановлено' : 'Обновляется' }}</span>
        </div>

        <div class="stepper" :class="{ 'stepper--cancelled': isCancelled }">
          <div v-for="(step, index) in steps" :key="step.key" class="step" :class="stepClass(index)">
            <div class="step__dot">
              <span v-if="stepState(index) === 'done'" class="material-icons">check</span>
              <span v-else>{{ index + 1 }}</span>
            </div>
            <div class="step__label">{{ step.label }}</div>
            <div v-if="index < steps.length - 1" class="step__line"></div>
          </div>
        </div>

        <div v-if="isCancelled" class="cancelled-note">
          <span class="material-icons">cancel</span>
          Заявка отменена. Прогресс остановлен.
        </div>

        <div class="now-next">
          <div class="now-next__item">
            <span>Сейчас</span>
            <p>{{ processing.now }}</p>
          </div>
          <div class="now-next__item">
            <span>Дальше</span>
            <p>{{ processing.next }}</p>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card__head">
          <h2>Плательщик</h2>
          <span class="muted">Демо-реквизиты</span>
        </div>
        <dl class="payer">
          <div><dt>Организация</dt><dd>{{ order.payer.name }}</dd></div>
          <div><dt>ИНН / КПП</dt><dd>{{ order.payer.inn }} / {{ order.payer.kpp }}</dd></div>
          <div><dt>Адрес</dt><dd>{{ order.payer.address }}</dd></div>
          <div><dt>Email</dt><dd>{{ order.payer.email }}</dd></div>
        </dl>
        <p class="fictional">Вымышленные демо-реквизиты. Не для реальных платежей.</p>
      </div>
    </section>

    <section class="card positions">
      <div class="positions__head">
        <div>
          <h2>Товарные позиции</h2>
          <p class="muted">Исходная заявка и предложения поставщиков.</p>
        </div>
        <label class="search">
          <span class="material-icons">search</span>
          <input v-model="search" type="search" placeholder="Найти позицию" aria-label="Найти позицию" />
        </label>
      </div>

      <div class="tabs" role="tablist">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="tab"
          :class="{ active: activeTab === tab.key }"
          type="button"
          role="tab"
          :aria-selected="activeTab === tab.key"
          @click="activeTab = tab.key"
        >
          {{ tab.label }} <span>{{ tab.count }}</span>
        </button>
      </div>

      <div class="table-wrap">
        <table class="positions-table">
          <caption class="sr-only">Товарные позиции заявки {{ order.number }}</caption>
          <thead>
            <tr>
              <th scope="col">№</th>
              <th scope="col">Позиция покупателя</th>
              <th scope="col">Предложение поставщика</th>
              <th scope="col" class="num">Кол-во</th>
              <th scope="col" class="num">Цена</th>
              <th scope="col" class="num">Сумма</th>
              <th scope="col">Отгрузка</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="item in filteredItems"
              :key="item.id"
              :class="{ 'row--pending': item.status === 'pending' }"
            >
              <td class="muted">{{ item.id }}</td>
              <td><div class="item-name">{{ item.clientName }}</div></td>
              <td>
                <template v-if="item.status === 'matched'">
                  <div class="supplier-name">{{ item.supplierName }}</div>
                  <div class="sku">{{ item.supplierSku }}</div>
                </template>
                <span v-else class="pending-inline">
                  <span class="chip chip--pending">Ожидает подбора</span>
                  <span class="muted">Предложение ещё не готово</span>
                </span>
              </td>
              <td class="num">{{ item.quantity }} {{ item.unit }}</td>
              <td class="num">{{ item.status === 'matched' ? money(item.unitPriceKopecks) : '-' }}</td>
              <td class="num strong">{{ item.status === 'matched' ? money(item.lineTotalKopecks) : '-' }}</td>
              <td class="eta">{{ item.status === 'matched' ? item.shippingEta : '-' }}</td>
            </tr>
            <tr v-if="!filteredItems.length">
              <td colspan="7" class="empty">Ничего не найдено.</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="cards-mobile">
        <article
          v-for="item in filteredItems"
          :key="'m' + item.id"
          class="position-card"
          :class="{ 'position-card--pending': item.status === 'pending' }"
        >
          <div class="position-card__top">
            <span class="muted">№ {{ item.id }}</span>
            <span v-if="item.status === 'pending'" class="chip chip--pending">Ожидает подбора</span>
            <span v-else class="chip chip--matched">Подобрано</span>
          </div>
          <h3>{{ item.clientName }}</h3>
          <div v-if="item.status === 'matched'" class="position-card__supplier">
            <span class="muted">Подобрано:</span> {{ item.supplierName }}
            <div class="sku">{{ item.supplierSku }}</div>
          </div>
          <p v-else class="pending-text">Предложение ещё не готово. Позиция не включена в итог.</p>
          <div class="position-card__grid">
            <div><span>Кол-во</span><strong>{{ item.quantity }} {{ item.unit }}</strong></div>
            <div><span>Цена</span><strong>{{ item.status === 'matched' ? money(item.unitPriceKopecks) : '-' }}</strong></div>
            <div><span>Сумма</span><strong>{{ item.status === 'matched' ? money(item.lineTotalKopecks) : '-' }}</strong></div>
            <div><span>Отгрузка</span><strong>{{ item.status === 'matched' ? item.shippingEta : '-' }}</strong></div>
          </div>
        </article>
        <div v-if="!filteredItems.length" class="empty">Ничего не найдено.</div>
      </div>

      <div class="positions__foot">
        <div v-if="pendingCount" class="pending-summary">
          <span class="material-icons">info</span>
          {{ pendingSummary }}
        </div>
        <div v-else class="muted">Все позиции подобраны.</div>
        <div class="total-line">
          <span>{{ totalLabel }}</span>
          <strong>{{ totalText }}</strong>
        </div>
      </div>
    </section>

    <section class="grid grid--two">
      <div class="card invoice-card">
        <div class="card__head">
          <h2>Счёт</h2>
          <span class="chip" :class="invoice.available ? 'chip--ok' : 'chip--muted'">
            {{ invoice.available ? 'Доступен' : 'Не выставлен' }}
          </span>
        </div>
        <div class="invoice-number">{{ order.invoice.number }}</div>
        <p class="muted">{{ invoice.label }}</p>
        <p class="fictional">Демо-счёт. Не для реальных платежей.</p>
        <div class="invoice-actions">
          <button class="btn btn--primary" type="button" :disabled="!invoice.available" @click="downloadInvoice">
            <span class="material-icons">download</span> Скачать
          </button>
          <button class="btn btn--ghost" type="button" :disabled="!invoice.available" @click="openPreview">
            <span class="material-icons">visibility</span> Предпросмотр
          </button>
          <button class="btn btn--ghost" type="button" :disabled="!invoice.available" @click="printInvoice">
            <span class="material-icons">print</span> Печать
          </button>
        </div>
        <p v-if="pendingCount && invoice.available" class="invoice-note">
          {{ pendingInvoiceNote }}
        </p>
      </div>

      <div v-if="liveMode" class="card live-card">
        <div class="card__head">
          <h2>История статусов</h2>
          <span class="muted">Live API</span>
        </div>
        <p v-if="liveError" class="fictional">{{ liveError }}</p>
        <div v-if="history.length" class="history-list">
          <div v-for="entry in history" :key="entry.id" class="history-item">
            <div class="history-item__top">
              <strong>{{ entry.axis === 'processing' ? 'Обработка' : 'Оплата' }}</strong>
              <span class="muted">{{ formatHistoryTime(entry.createdAt) }}</span>
            </div>
            <div>{{ historyStatusLabel(entry, entry.fromStatus) }} → {{ historyStatusLabel(entry, entry.toStatus) }}</div>
            <div v-if="entry.reason" class="muted">{{ entry.reason }}</div>
          </div>
        </div>
        <p v-else class="muted">Записей истории пока нет.</p>
        <p class="demo-note">Live-режим: данные из PostgreSQL, действия сохраняются на сервере.</p>
      </div>
      <div v-else class="card demo-card">
        <div class="card__head">
          <h2>Демо-состояния</h2>
          <span class="muted">Один клик</span>
        </div>
        <div class="preset-chips">
          <button
            v-for="preset in available"
            :key="preset.key"
            class="preset-chip"
            :class="{ active: order._preset === preset.key }"
            type="button"
            @click="selectPreset(preset.key)"
          >
            {{ preset.label }}
          </button>
        </div>
        <details class="advanced">
          <summary>Advanced: выбрать статусы вручную</summary>
          <div class="advanced__row">
            <label>
              Обработка
              <select v-model="advancedProcessing" @change="applyAdvanced">
                <option v-for="option in processingOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
              </select>
            </label>
            <label>
              Оплата
              <select v-model="advancedPayment" @change="applyAdvanced">
                <option v-for="option in paymentOptions" :key="option.value" :value="option.value">{{ option.label }}</option>
              </select>
            </label>
          </div>
          <p class="muted">Невалидные комбинации сбрасываются.</p>
        </details>
        <p class="demo-note">Демо-режим: данные и действия локальные, без бэкенда.</p>
      </div>
    </section>

    <footer class="footer">
      <span>plazma · демо-прототип кабинета покупателя</span>
      <span>Заявка №{{ order.number }} · все реквизиты вымышлены</span>
    </footer>
  </main>

  <q-dialog v-model="previewOpen">
    <div class="preview-card">
      <div class="preview-head">
        <strong>Предпросмотр счёта</strong>
        <button class="icon-btn" type="button" @click="previewOpen = false" aria-label="Закрыть">
          <span class="material-icons">close</span>
        </button>
      </div>
      <div class="preview-body">
        <iframe v-if="invoice.href" :src="invoice.href" title="Предпросмотр счёта"></iframe>
        <div v-else class="empty">Счёт недоступен.</div>
      </div>
    </div>
  </q-dialog>

  <div id="invoice-print" class="print-invoice" aria-hidden="true">
    <h1>ДЕМО-СЧЁТ</h1>
    <p>{{ order.invoice.number }} / Заявка №{{ order.number }}</p>
    <p>ВЫМЫШЛЕННЫЕ ДАННЫЕ. НЕ ДЛЯ РЕАЛЬНЫХ ПЛАТЕЖЕЙ.</p>
    <p>Плательщик: {{ order.payer.name }}</p>
    <p>ИНН {{ order.payer.inn }} / КПП {{ order.payer.kpp }}</p>
    <p>{{ order.payer.address }} / {{ order.payer.email }}</p>
    <table>
      <thead>
        <tr><th>№</th><th>Товар поставщика</th><th>Кол-во</th><th>Цена</th><th>Сумма</th></tr>
      </thead>
      <tbody>
        <tr v-for="item in order.items.filter(i => i.status === 'matched')" :key="'print' + item.id">
          <td>{{ item.id }}</td>
          <td>{{ item.supplierName }}</td>
          <td>{{ item.quantity }} {{ item.unit }}</td>
          <td>{{ money(item.unitPriceKopecks) }}</td>
          <td>{{ money(item.lineTotalKopecks) }}</td>
        </tr>
      </tbody>
    </table>
    <p class="print-total">Итого к оплате: {{ totalText }}</p>
    <p v-if="pendingCount">Позиция {{ pendingIds }} ожидает подбора и не включена в итог.</p>
    <p>Демо-документ / Вымышленные реквизиты / Не для реальных платежей</p>
  </div>
</div>
`
  };

  const app = createApp(App);
  app.use(Quasar, { config: {} });
  Quasar.lang.set(Quasar.lang.ru);
  app.mount("#app");
})();

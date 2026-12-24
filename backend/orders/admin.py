from django.contrib import admin, messages

from orders.models import (
    Customer,
    Invoice,
    Membership,
    Order,
    OrderItem,
    OrderStatusHistory,
    Payment,
)
from orders.services.status_machine import DomainError
from orders.services.workflow import (
    cancel_order,
    complete_matching,
    match_item,
    pay_order,
    ship_order,
)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    fields = (
        "line_no",
        "client_name",
        "supplier_name",
        "supplier_sku",
        "quantity",
        "unit",
        "unit_price_kopecks",
        "shipping_eta",
        "match_status",
        "is_demo",
    )
    readonly_fields = ("line_no", "client_name", "unit")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "number",
        "customer",
        "processing_status",
        "payment_status",
        "total_kopecks",
        "is_demo",
    )
    list_filter = ("processing_status", "payment_status", "is_demo")
    search_fields = ("number", "customer__name")
    readonly_fields = ("total_kopecks", "processing_status", "payment_status", "created_at", "updated_at")
    inlines = [OrderItemInline]
    actions = ["action_complete_matching", "action_mark_paid", "action_ship", "action_cancel"]

    def save_formset(self, request, form, formset, change):
        super().save_formset(request, form, formset, change)
        if formset.model is not OrderItem:
            return
        order = form.instance
        changed_forms = []
        for inline_form in formset.forms:
            cleaned = getattr(inline_form, "cleaned_data", None)
            if not cleaned or cleaned.get("DELETE") or not inline_form.has_changed():
                continue
            changed_forms.append((inline_form, cleaned))
        for inline_form, cleaned in changed_forms:
            payload = {
                "status": cleaned.get("match_status", "matched"),
                "supplierName": cleaned.get("supplier_name"),
                "supplierSku": cleaned.get("supplier_sku"),
                "quantity": cleaned.get("quantity"),
                "unitPriceKopecks": cleaned.get("unit_price_kopecks"),
                "shippingEta": cleaned.get("shipping_eta"),
                "isMock": cleaned.get("is_demo", False),
            }
            try:
                match_item(order, inline_form.instance.line_no, payload, actor=request.user)
            except DomainError as exc:
                messages.error(request, f"{inline_form.instance.line_no}: {exc.message}")
        order.refresh_from_db()

    def _run(self, request, queryset, func, success):
        for order in queryset:
            try:
                func(order, actor=request.user)
                self.message_user(request, f"{order.number}: {success}", messages.SUCCESS)
            except DomainError as exc:
                self.message_user(request, f"{order.number}: {exc.message}", messages.ERROR)

    @admin.action(description="complete matching and issue full invoice")
    def action_complete_matching(self, request, queryset):
        self._run(request, queryset, complete_matching, "offer ready")

    @admin.action(description="mark paid (mock)")
    def action_mark_paid(self, request, queryset):
        self._run(request, queryset, pay_order, "paid")

    @admin.action(description="ship order")
    def action_ship(self, request, queryset):
        self._run(request, queryset, ship_order, "shipped")

    @admin.action(description="cancel order")
    def action_cancel(self, request, queryset):
        self._run(
            request,
            queryset,
            lambda order, actor: cancel_order(order, "cancelled from django admin", actor=actor),
            "cancelled",
        )


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ("name", "inn", "kpp", "email", "is_fictional")
    search_fields = ("name", "inn", "email")


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "customer", "role")
    list_filter = ("role",)


@admin.register(OrderStatusHistory)
class OrderStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ("order", "axis", "from_status", "to_status", "actor", "created_at")
    list_filter = ("axis", "to_status")
    search_fields = ("order__number", "reason")
    readonly_fields = ("order", "axis", "from_status", "to_status", "actor", "reason", "meta", "created_at")


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("order", "number", "version", "kind", "status", "total_kopecks", "issued_at")
    list_filter = ("kind", "status")
    readonly_fields = (
        "order",
        "number",
        "version",
        "kind",
        "status",
        "total_kopecks",
        "matched_count",
        "total_count",
        "snapshot",
        "pdf_file",
        "issued_at",
        "created_at",
    )


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("invoice", "amount_kopecks", "status", "provider", "paid_at")
    list_filter = ("status", "provider")
    readonly_fields = ("invoice", "amount_kopecks", "status", "provider", "idempotency_key", "paid_at", "created_at")

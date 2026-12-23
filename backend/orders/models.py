from django.conf import settings
from django.db import models

from orders.constants import ITEM_STATUSES, PAYMENT_ORDER, PROCESSING_ORDER


class Customer(models.Model):
    name = models.CharField(max_length=255)
    inn = models.CharField(max_length=32)
    kpp = models.CharField(max_length=32, blank=True)
    address = models.TextField(blank=True)
    email = models.EmailField(blank=True)
    is_fictional = models.BooleanField(default=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    ROLE_CHOICES = [
        ("buyer_admin", "buyer admin"),
        ("buyer_user", "buyer user"),
        ("manager", "manager"),
        ("admin", "admin"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    customer = models.ForeignKey(
        Customer,
        on_delete=models.CASCADE,
        related_name="memberships",
        null=True,
        blank=True,
    )
    role = models.CharField(max_length=32, choices=ROLE_CHOICES)

    class Meta:
        unique_together = [("user", "customer", "role")]

    def __str__(self):
        return f"{self.user} / {self.role}"


class Order(models.Model):
    number = models.CharField(max_length=32, unique=True)
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders")
    processing_status = models.CharField(max_length=32)
    payment_status = models.CharField(max_length=32)
    currency = models.CharField(max_length=8, default="RUB")
    total_kopecks = models.BigIntegerField(null=True, blank=True)
    comment = models.TextField(blank=True)
    is_demo = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "number"]

    def __str__(self):
        return f"order {self.number}"


class OrderItem(models.Model):
    STATUS_CHOICES = [(value, value) for value in ITEM_STATUSES]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    line_no = models.PositiveIntegerField()
    client_name = models.TextField()
    supplier_name = models.TextField(null=True, blank=True)
    supplier_sku = models.CharField(max_length=64, null=True, blank=True)
    quantity = models.PositiveIntegerField()
    unit = models.CharField(max_length=32, default="шт.")
    unit_price_kopecks = models.BigIntegerField(null=True, blank=True)
    line_total_kopecks = models.BigIntegerField(null=True, blank=True)
    shipping_eta = models.CharField(max_length=255, null=True, blank=True)
    match_status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="pending")
    is_demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["line_no"]
        unique_together = [("order", "line_no")]

    def save(self, *args, **kwargs):
        if self.match_status == "matched" and self.unit_price_kopecks is not None:
            self.line_total_kopecks = self.unit_price_kopecks * self.quantity
        else:
            self.line_total_kopecks = None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.order.number} / {self.line_no}"


class OrderStatusHistory(models.Model):
    AXIS_CHOICES = [("processing", "processing"), ("payment", "payment")]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="history")
    axis = models.CharField(max_length=16, choices=AXIS_CHOICES)
    from_status = models.CharField(max_length=32, blank=True)
    to_status = models.CharField(max_length=32)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_status_history",
    )
    reason = models.TextField(blank=True)
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]

    def __str__(self):
        return f"{self.order.number} {self.axis}: {self.from_status} -> {self.to_status}"


class Invoice(models.Model):
    KIND_CHOICES = [("preliminary", "preliminary"), ("full", "full")]
    STATUS_CHOICES = [
        ("draft", "draft"),
        ("issued", "issued"),
        ("superseded", "superseded"),
        ("void", "void"),
    ]

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="invoices")
    number = models.CharField(max_length=64)
    version = models.PositiveIntegerField(default=1)
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="issued")
    total_kopecks = models.BigIntegerField()
    matched_count = models.PositiveIntegerField()
    total_count = models.PositiveIntegerField()
    snapshot = models.JSONField(default=dict)
    pdf_file = models.FileField(upload_to="invoices/", blank=True, null=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version", "-id"]
        unique_together = [("order", "number", "version")]

    def __str__(self):
        return f"{self.number} v{self.version} ({self.kind})"


class Payment(models.Model):
    STATUS_CHOICES = [
        ("pending", "pending"),
        ("paid", "paid"),
        ("refunded", "refunded"),
        ("failed", "failed"),
    ]

    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount_kopecks = models.BigIntegerField()
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default="pending")
    provider = models.CharField(max_length=32, default="mock")
    idempotency_key = models.CharField(max_length=128, null=True, blank=True, unique=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"payment {self.invoice.number} {self.status}"

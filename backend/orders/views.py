from django.http import FileResponse
from django.views.decorators.clickjacking import xframe_options_sameorigin
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from orders.models import Order
from orders.permissions import (
    authorize_buyer,
    authorize_manager,
    authorize_read,
)
from orders.services.presentation import (
    serialize_history,
    serialize_invoice,
    serialize_meta,
    serialize_order,
)
from orders.services.status_machine import DomainError
from orders.services.workflow import (
    accept_order,
    cancel_order,
    complete_matching,
    confirm_offer,
    current_invoice,
    ensure_invoice_pdf,
    issue_invoice,
    match_item,
    pay_order,
    request_changes,
    ship_order,
)


def get_order(number):
    try:
        return Order.objects.select_related("customer").prefetch_related("items").get(number=number)
    except Order.DoesNotExist as exc:
        raise NotFound("order not found") from exc


def domain_error_response(exc):
    return Response(
        {
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
        },
        status=exc.status_code,
    )


def payload_dict(request):
    if isinstance(request.data, dict):
        return request.data
    raise ValidationError("request body must be a json object")


class OrderDetailView(APIView):
    def get(self, request, number):
        order = get_order(number)
        authorize_read(request, order)
        return Response(serialize_order(order))


class OrderHistoryView(APIView):
    def get(self, request, number):
        order = get_order(number)
        authorize_read(request, order)
        return Response({"results": serialize_history(order)})


class OrderInvoiceView(APIView):
    def get(self, request, number):
        order = get_order(number)
        authorize_read(request, order)
        return Response(serialize_invoice(order, current_invoice(order)))


class OrderInvoicePdfView(APIView):
    @xframe_options_sameorigin
    def get(self, request, number):
        order = get_order(number)
        authorize_read(request, order)
        invoice = current_invoice(order)
        if invoice is None:
            raise NotFound("invoice not found")
        try:
            ensure_invoice_pdf(invoice)
        except RuntimeError as exc:
            return Response(
                {"code": "invoice_unavailable", "message": str(exc), "details": {}},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        filename = f"invoice-{invoice.number}-full.pdf" if invoice.kind == "full" else f"invoice-{invoice.number}.pdf"
        as_attachment = request.query_params.get("download") == "1"
        return FileResponse(
            open(invoice.pdf_file.path, "rb"),
            content_type="application/pdf",
            as_attachment=as_attachment,
            filename=filename,
        )


class OrderConfirmView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_buyer(request, order, admin_only=True)
        try:
            confirm_offer(order, actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderRequestChangesView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_buyer(request, order)
        data = payload_dict(request)
        try:
            request_changes(order, data.get("reason", ""), actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderPayView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_buyer(request, order, admin_only=True)
        idempotency_key = request.headers.get("Idempotency-Key", "")
        try:
            pay_order(order, idempotency_key=idempotency_key, actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderAcceptView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_buyer(request, order)
        try:
            accept_order(order, actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderItemUpdateView(APIView):
    def patch(self, request, number, line_no):
        order = get_order(number)
        authorize_manager(request, order)
        data = payload_dict(request)
        try:
            match_item(order, line_no, data, actor=request.user)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderCompleteMatchingView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_manager(request, order)
        try:
            complete_matching(order, actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderShipView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_manager(request, order)
        try:
            ship_order(order, actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderCancelView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_manager(request, order)
        data = payload_dict(request)
        try:
            cancel_order(order, data.get("reason", ""), actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class OrderInvoiceIssueView(APIView):
    def post(self, request, number):
        order = get_order(number)
        authorize_manager(request, order)
        data = request.data if isinstance(request.data, dict) else {}
        kind = data.get("kind")
        if kind not in (None, "preliminary", "full"):
            raise ValidationError("kind must be preliminary or full")
        try:
            issue_invoice(order, kind=kind, actor=request.user if request.user.is_authenticated else None)
        except DomainError as exc:
            return domain_error_response(exc)
        order.refresh_from_db()
        return Response(serialize_order(order))


class MetaView(APIView):
    def get(self, request):
        return Response(serialize_meta())

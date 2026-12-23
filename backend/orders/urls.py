from django.urls import path

from orders import views

urlpatterns = [
    path("meta/statuses/", views.MetaView.as_view(), name="meta-statuses"),
    path("orders/<str:number>/", views.OrderDetailView.as_view(), name="order-detail"),
    path("orders/<str:number>/history/", views.OrderHistoryView.as_view(), name="order-history"),
    path("orders/<str:number>/invoice/", views.OrderInvoiceView.as_view(), name="order-invoice"),
    path("orders/<str:number>/invoice.pdf", views.OrderInvoicePdfView.as_view(), name="order-invoice-pdf"),
    path("orders/<str:number>/confirm/", views.OrderConfirmView.as_view(), name="order-confirm"),
    path("orders/<str:number>/request-changes/", views.OrderRequestChangesView.as_view(), name="order-request-changes"),
    path("orders/<str:number>/pay/", views.OrderPayView.as_view(), name="order-pay"),
    path("orders/<str:number>/accept/", views.OrderAcceptView.as_view(), name="order-accept"),
    path("orders/<str:number>/items/<int:line_no>/", views.OrderItemUpdateView.as_view(), name="order-item-update"),
    path("orders/<str:number>/complete-matching/", views.OrderCompleteMatchingView.as_view(), name="order-complete-matching"),
    path("orders/<str:number>/ship/", views.OrderShipView.as_view(), name="order-ship"),
    path("orders/<str:number>/cancel/", views.OrderCancelView.as_view(), name="order-cancel"),
    path("orders/<str:number>/invoice/issue/", views.OrderInvoiceIssueView.as_view(), name="order-invoice-issue"),
]

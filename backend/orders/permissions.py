from django.conf import settings
from rest_framework.exceptions import NotAuthenticated, PermissionDenied


def is_manager(user):
    if not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return True
    return user.memberships.filter(role__in=["manager", "admin"]).exists()


def is_buyer_for(user, order, admin_only=False):
    if not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return True
    roles = ["buyer_admin"] if admin_only else ["buyer_admin", "buyer_user"]
    return user.memberships.filter(customer=order.customer, role__in=roles).exists()


def demo_bypass(request, order):
    return bool(settings.DEMO_MODE and order.is_demo)


def authorize_read(request, order):
    if demo_bypass(request, order):
        return
    user = request.user
    if not user.is_authenticated:
        raise NotAuthenticated()
    if is_manager(user) or is_buyer_for(user, order):
        return
    raise PermissionDenied("forbidden")


def authorize_manager(request, order):
    if demo_bypass(request, order):
        return
    user = request.user
    if not user.is_authenticated:
        raise NotAuthenticated()
    if not is_manager(user):
        raise PermissionDenied("forbidden")


def authorize_buyer(request, order, admin_only=False):
    if demo_bypass(request, order):
        return
    user = request.user
    if not user.is_authenticated:
        raise NotAuthenticated()
    if is_manager(user):
        return
    if is_buyer_for(user, order, admin_only=admin_only):
        return
    raise PermissionDenied("forbidden")

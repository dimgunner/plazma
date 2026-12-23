from django.contrib import admin
from django.http import FileResponse
from django.urls import include, path, re_path
from django.views.static import serve

from config.settings import ROOT_DIR


def home_view(request):
    index_path = ROOT_DIR / "index.html"
    return FileResponse(open(index_path, "rb"), content_type="text/html; charset=utf-8")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("orders.urls")),
    re_path(
        r"^(?P<path>(?:css|js|lib|data)/.+)$",
        serve,
        {"document_root": ROOT_DIR},
    ),
    path("", home_view, name="home"),
]

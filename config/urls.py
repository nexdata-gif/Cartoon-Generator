from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("cartoons.urls")),
    # Local tool: serve generated images straight from disk, even with DEBUG off.
    # If you ever put this on the public internet, serve /media/ from your web server instead.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]

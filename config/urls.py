from django.urls import include, path

from portal.admin import admin_site

handler403 = "portal.views.error_403"
handler404 = "portal.views.error_404"

urlpatterns = [
    path("admin/", admin_site.urls),
    path("", include("portal.urls")),
]

from django.contrib import admin
from django.urls import include, path

from applications.views import DashboardView

urlpatterns = [
    path("", DashboardView.as_view(), name="dashboard"),
    path("", include("accounts.urls")),
    path("admin/", admin.site.urls),
]

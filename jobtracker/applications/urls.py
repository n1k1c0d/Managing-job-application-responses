from django.urls import path

from . import views

app_name = "applications"

urlpatterns = [
    path("", views.JobApplicationListView.as_view(), name="list"),
    path("export/", views.JobApplicationExportView.as_view(), name="export"),
    path("create/", views.JobApplicationCreateView.as_view(), name="create"),
    path("<int:pk>/", views.JobApplicationDetailView.as_view(), name="detail"),
    path("<int:pk>/edit/", views.JobApplicationUpdateView.as_view(), name="update"),
    path("<int:pk>/delete/", views.JobApplicationDeleteView.as_view(), name="delete"),
]

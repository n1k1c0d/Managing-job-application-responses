from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from .forms import JobApplicationForm
from .mixins import OwnerRequiredMixin
from .models import JobApplication


class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = "applications/dashboard.html"


class JobApplicationListView(OwnerRequiredMixin, ListView):
    model = JobApplication
    template_name = "applications/application_list.html"
    context_object_name = "applications"


class JobApplicationDetailView(OwnerRequiredMixin, DetailView):
    model = JobApplication
    template_name = "applications/application_detail.html"
    context_object_name = "application"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        url = self.object.vacancy_url
        context["vacancy_link"] = (
            url if url.lower().startswith(("http://", "https://")) else ""
        )
        return context


class JobApplicationCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    model = JobApplication
    form_class = JobApplicationForm
    template_name = "applications/application_form.html"
    success_message = "Отклик успешно создан"

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class JobApplicationUpdateView(OwnerRequiredMixin, SuccessMessageMixin, UpdateView):
    model = JobApplication
    form_class = JobApplicationForm
    template_name = "applications/application_form.html"
    success_message = "Отклик успешно обновлён"


class JobApplicationDeleteView(OwnerRequiredMixin, SuccessMessageMixin, DeleteView):
    model = JobApplication
    template_name = "applications/application_confirm_delete.html"
    context_object_name = "application"
    http_method_names = ["get", "post", "head", "options"]
    success_url = reverse_lazy("applications:list")
    success_message = "Отклик успешно удалён"

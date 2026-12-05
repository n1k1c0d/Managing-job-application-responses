from datetime import datetime, time, timedelta

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.db.models import Count, F, Q
from django.http import HttpResponse
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
    View,
)

from .export import write_applications_csv
from .forms import JobApplicationForm
from .mixins import OwnerRequiredMixin
from .models import JobApplication


def _percentage(count, total):
    return round(100 * count / total, 1) if total else 0


def _reminder_context(applications, now):
    today = timezone.localdate(now)
    period_end = timezone.make_aware(
        datetime.combine(today + timedelta(days=7), time.min)
    )
    status = JobApplication.Status
    contacts = (
        applications.filter(status__in=(status.APPLIED, status.INTERVIEW))
        .only("title", "company", "follow_up_at")
        .order_by("follow_up_at", "id")
    )
    overdue = list(contacts.filter(follow_up_at__lt=today))
    due_today = list(contacts.filter(follow_up_at=today))
    interviews = list(
        applications.filter(
            status=status.INTERVIEW, interview_at__gte=now, interview_at__lt=period_end
        )
        .only("title", "company", "interview_at")
        .order_by("interview_at", "id")
    )
    return {
        "overdue_follow_ups": overdue,
        "today_follow_ups": due_today,
        "upcoming_interviews": interviews,
        "overdue_count": len(overdue),
        "today_count": len(due_today),
        "upcoming_interviews_count": len(interviews),
    }


class DashboardView(LoginRequiredMixin, TemplateView):
    template_name = "applications/dashboard.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()
        applications = JobApplication.objects.filter(user=self.request.user)
        status = JobApplication.Status
        stats = applications.aggregate(
            total=Count("pk"),
            **{stage.value: Count("pk", filter=Q(status=stage)) for stage in status},
        )
        submitted = sum(
            stats[stage]
            for stage in (
                status.APPLIED,
                status.INTERVIEW,
                status.OFFER,
                status.REJECTED,
            )
        )
        stats["submitted_total"] = submitted

        context.update(
            **_reminder_context(applications, now),
            stats=stats,
            interview_percentage=_percentage(stats[status.INTERVIEW], submitted),
            offer_conversion=_percentage(stats[status.OFFER], submitted),
            status_distribution=[
                {
                    "status": stage.value,
                    "label": stage.label,
                    "count": stats[stage],
                    "percentage": _percentage(stats[stage], stats["total"]),
                }
                for stage in status
            ],
            recent_applications=applications.only(
                "title", "company", "status", "salary", "created_at"
            ).order_by("-created_at", "-id")[:5],
        )
        return context


class JobApplicationListView(OwnerRequiredMixin, ListView):
    model = JobApplication
    template_name = "applications/application_list.html"
    context_object_name = "applications"
    search_limit = 200
    sort_options = {
        "newest": ("Сначала новые", ("-created_at", "-id")),
        "oldest": ("Сначала старые", ("created_at", "id")),
        "salary_desc": (
            "По убыванию зарплаты",
            (F("salary").desc(nulls_last=True), "-id"),
        ),
        "salary_asc": (
            "По возрастанию зарплаты",
            (F("salary").asc(nulls_last=True), "id"),
        ),
    }

    def get_queryset(self):
        self.owned_applications = super().get_queryset()
        queryset = self.owned_applications
        params = self.request.GET
        self.query = " ".join(params.get("q", "").split())
        self.search_error = ""
        if len(self.query) > self.search_limit:
            self.search_error = (
                f"Введите не более {self.search_limit} символов для поиска."
            )
        elif "\x00" in self.query:
            self.search_error = "Поисковый запрос содержит недопустимый символ."
        elif self.query:
            queryset = queryset.filter(
                Q(title__icontains=self.query) | Q(company__icontains=self.query)
            )

        status = params.get("status", "")
        self.status = status if status in JobApplication.Status.values else ""
        if self.status:
            queryset = queryset.filter(status=self.status)

        sort = params.get("sort", "")
        self.sort = sort if sort in self.sort_options else "newest"
        return queryset.order_by(*self.sort_options[self.sort][1])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        filtering = self.status or (self.query and not self.search_error)
        context.update(
            q=self.query,
            status=self.status,
            sort=self.sort,
            search_error=self.search_error,
            search_limit=self.search_limit,
            statuses=JobApplication.Status.choices,
            sort_choices=[
                (key, label) for key, (label, _) in self.sort_options.items()
            ],
            no_matches=bool(filtering)
            and not self.object_list
            and self.owned_applications.exists(),
        )
        return context


class JobApplicationExportView(LoginRequiredMixin, View):
    def get(self, request):
        applications = (
            JobApplication.objects.filter(user=request.user)
            .only(
                "title",
                "company",
                "status",
                "salary",
                "applied_at",
                "interview_at",
                "follow_up_at",
                "vacancy_url",
            )
            .order_by("-created_at", "-id")
        )
        filename = f"jobtracker_applications_{timezone.localdate().isoformat()}.csv"
        response = HttpResponse(
            content_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "private, no-store",
            },
        )
        write_applications_csv(response, applications.iterator())
        return response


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

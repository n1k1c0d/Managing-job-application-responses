from django.conf import settings
from django.db import models
from django.urls import reverse


class JobApplication(models.Model):
    class Status(models.TextChoices):
        SAVED = "saved", "Сохранена"
        APPLIED = "applied", "Отклик отправлен"
        INTERVIEW = "interview", "Собеседование"
        OFFER = "offer", "Получен оффер"
        REJECTED = "rejected", "Отказ"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="applications",
        verbose_name="Пользователь",
    )
    title = models.CharField("Вакансия", max_length=200)
    company = models.CharField("Компания", max_length=200)
    vacancy_url = models.URLField("Ссылка на вакансию", max_length=500, blank=True)
    status = models.CharField(
        "Статус", max_length=20, choices=Status, default=Status.SAVED
    )
    salary = models.PositiveIntegerField("Зарплата в месяц, ₽", null=True, blank=True)
    notes = models.TextField("Заметки", blank=True)
    applied_at = models.DateField("Дата отклика", null=True, blank=True)
    interview_at = models.DateTimeField("Собеседование", null=True, blank=True)
    follow_up_at = models.DateField("Дата повторного контакта", null=True, blank=True)
    created_at = models.DateTimeField("Дата создания", auto_now_add=True)
    updated_at = models.DateTimeField("Дата изменения", auto_now=True)

    class Meta:
        verbose_name = "отклик"
        verbose_name_plural = "отклики"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.title} — {self.company}"

    def get_absolute_url(self):
        return reverse("applications:detail", kwargs={"pk": self.pk})

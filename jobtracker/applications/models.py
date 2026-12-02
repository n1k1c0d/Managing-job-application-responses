from django.db import models
from django.utils import timezone


class Application(models.Model):
    class Status(models.TextChoices):
        APPLIED = "applied", "Отклик отправлен"
        INTERVIEW = "interview", "Собеседование"
        OFFER = "offer", "Оффер"
        REJECTED = "rejected", "Отказ"

    company = models.CharField("Компания", max_length=200)
    position = models.CharField("Вакансия", max_length=200)
    vacancy_url = models.URLField("Ссылка на вакансию", blank=True)
    applied_on = models.DateField("Дата отклика", default=timezone.localdate)
    status = models.CharField(
        "Статус", max_length=16, choices=Status, default=Status.APPLIED
    )
    notes = models.TextField("Заметки", blank=True)

    class Meta:
        verbose_name = "отклик"
        verbose_name_plural = "отклики"
        ordering = ["-applied_on", "-pk"]

    def __str__(self):
        return f"{self.position} — {self.company}"

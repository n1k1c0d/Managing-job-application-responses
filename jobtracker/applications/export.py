import csv

from django.utils import timezone

CSV_HEADERS = (
    "Название вакансии",
    "Компания",
    "Статус",
    "Зарплата, RUB",
    "Дата отклика",
    "Дата собеседования",
    "Дата повторного контакта",
    "Ссылка на вакансию",
)


def safe_csv_text(value: str) -> str:
    stripped = value.lstrip()
    leading_space = value[: len(value) - len(stripped)]
    if stripped.startswith(("=", "+", "-", "@")) or any(
        char in leading_space for char in "\t\r\n"
    ):
        return "'" + value
    return value


def write_applications_csv(response, applications):
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(CSV_HEADERS)
    for application in applications:
        interview = application.interview_at
        writer.writerow(
            (
                safe_csv_text(application.title),
                safe_csv_text(application.company),
                safe_csv_text(application.get_status_display()),
                application.salary,
                application.applied_at,
                timezone.localtime(interview).strftime("%Y-%m-%d %H:%M")
                if interview is not None
                else "",
                application.follow_up_at,
                safe_csv_text(application.vacancy_url),
            )
        )

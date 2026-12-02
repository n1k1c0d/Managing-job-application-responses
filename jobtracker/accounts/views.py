from django.contrib.auth.forms import UserCreationForm
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic import CreateView


@method_decorator(sensitive_post_parameters("password1", "password2"), name="dispatch")
class RegisterView(SuccessMessageMixin, CreateView):
    form_class = UserCreationForm
    template_name = "registration/register.html"
    success_url = reverse_lazy("accounts:login")
    success_message = "Аккаунт создан. Теперь вы можете войти."

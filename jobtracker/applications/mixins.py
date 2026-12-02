from django.contrib.auth.mixins import LoginRequiredMixin


class OwnerRequiredMixin(LoginRequiredMixin):
    """Limit a user-facing view's queryset to records owned by the signed-in user."""

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

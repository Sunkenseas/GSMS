from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from django.db import transaction

from .models import InviteCode, UserAccessControl


class CustomUserCreationForm(UserCreationForm):
    invite_code = forms.CharField(label="邀请码", max_length=32)

    class Meta:
        model = User
        fields = ("username", "email", "password1", "password2", "invite_code")

    def clean_invite_code(self):
        code = self.cleaned_data["invite_code"]
        if not InviteCode.objects.filter(code=code, is_active=True).exists():
            raise forms.ValidationError("邀请码无效或已使用。")
        return code

    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            with transaction.atomic():
                used = InviteCode.objects.filter(
                    code=self.cleaned_data["invite_code"], is_active=True
                ).update(is_active=False)
                if not used:
                    raise forms.ValidationError("邀请码无效或已使用。")
                user.save()
                UserAccessControl.objects.create(user=user)
        return user

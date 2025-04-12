from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import InviteCode, UserAccessControl

class CustomUserCreationForm(UserCreationForm):
    invite_code = forms.CharField(
        label='邀请码',
        max_length=32,
        required=True,
        help_text='请输入有效的邀请码'
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password1', 'password2', 'invite_code')

    def clean_invite_code(self):
        code = self.cleaned_data.get('invite_code')
        try:
            invite = InviteCode.objects.get(code=code, is_active=True)
            return code
        except InviteCode.DoesNotExist:
            raise forms.ValidationError('无效的邀请码')
            
    def save(self, commit=True):
        # 保存基础用户信息
        user = super().save(commit=False)
        
        if commit:
            user.save()
            # 创建用户访问控制记录
            UserAccessControl.objects.create(user=user, is_blocked=False)
            
            # 使用过的邀请码设为无效
            code = self.cleaned_data.get('invite_code')
            try:
                invite = InviteCode.objects.get(code=code, is_active=True)
                invite.is_active = False
                invite.save()
            except InviteCode.DoesNotExist:
                pass  # 已在clean_invite_code中验证，这里不应该发生
                
        return user 
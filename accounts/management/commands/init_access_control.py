from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from accounts.models import UserAccessControl


class Command(BaseCommand):
    help = "为所有用户初始化UserAccessControl记录"

    def handle(self, *args, **options):
        users = User.objects.all()
        created_count = 0
        existed_count = 0

        for user in users:
            access_control, created = UserAccessControl.objects.get_or_create(user=user)
            if created:
                created_count += 1
                self.stdout.write(
                    self.style.SUCCESS(f"为用户 {user.username} 创建了访问控制记录")
                )
            else:
                existed_count += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"用户 {user.username} 已有访问控制记录，is_blocked={access_control.is_blocked}"
                    )
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"完成! 新建 {created_count} 条记录，已存在 {existed_count} 条记录。"
            )
        )

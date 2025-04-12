import os
import random
import string
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User

class Command(BaseCommand):
    help = '如果系统中没有超级管理员，则创建一个'

    def generate_random_string(self, min_length, max_length):
        length = random.randint(min_length, max_length)
        chars = string.ascii_letters + string.digits
        return ''.join(random.choice(chars) for _ in range(length))

    def handle(self, *args, **options):
        if not User.objects.filter(is_superuser=True).exists():
            username = self.generate_random_string(8, 17)
            password = self.generate_random_string(8, 18)
            
            User.objects.create_superuser(username=username, 
                                        email=f'{username}@example.com',
                                        password=password)
            
            # 将信息保存到文件
            with open('adminlist.txt', 'w', encoding='utf-8') as f:
                f.write(f'超级管理员账号信息：\n用户名：{username}\n密码：{password}\n')
            
            self.stdout.write(
                self.style.SUCCESS(
                    f'\n成功创建超级管理员！\n'
                    f'用户名：{username}\n'
                    f'密码：{password}\n'
                    f'该信息已保存到 adminlist.txt 文件中\n'
                )
            )
        else:
            self.stdout.write(self.style.SUCCESS('系统中已存在超级管理员，无需创建')) 
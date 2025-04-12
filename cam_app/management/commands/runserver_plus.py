import os
import sys
import subprocess
from django.core.management.base import BaseCommand
from django.conf import settings

class Command(BaseCommand):
    help = '使用daphne启动支持WebSocket的服务器'

    def add_arguments(self, parser):
        parser.add_argument(
            '--host',
            default='0.0.0.0',
            help='服务器主机地址'
        )
        parser.add_argument(
            '--port',
            default='8000',
            help='服务器端口'
        )
        parser.add_argument(
            '--reload',
            action='store_true',
            help='启用自动重载'
        )

    def handle(self, *args, **options):
        host = options['host']
        port = options['port']
        reload_flag = options['reload']

        # 构建daphne命令
        cmd = [
            'daphne',
            '-b', host,
            '-p', port,
            'cam_project.asgi:application'
        ]

        if reload_flag:
            # 如果启用了重载，使用watchfiles进行监控
            try:
                import watchfiles
            except ImportError:
                self.stdout.write(self.style.WARNING(
                    '要使用自动重载功能，请先安装watchfiles: pip install watchfiles'
                ))
                return

            def run_server():
                process = subprocess.Popen(cmd)
                return process

            # 监控项目文件变化
            watch_paths = [settings.BASE_DIR]
            self.stdout.write(f"启动服务器于 {host}:{port}")
            self.stdout.write("启用自动重载...")
            
            for changes in watchfiles.watch(*watch_paths):
                self.stdout.write("检测到文件变化，重启服务器...")
                process = run_server()
                process.wait()
        else:
            # 直接运行daphne
            self.stdout.write(f"启动服务器于 {host}:{port}")
            os.execvp('daphne', cmd) 
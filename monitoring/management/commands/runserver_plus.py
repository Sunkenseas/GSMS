"""Compatibility entry point for existing local launch scripts."""

from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "兼容旧脚本。新用法为 python gsms.py start。"

    def add_arguments(self, parser):
        parser.add_argument("--host", default="127.0.0.1")
        parser.add_argument("--port", type=int, default=8000)
        parser.add_argument("--reload", action="store_true")

    def handle(self, *args, **options):
        host = options["host"]
        address = f"[{host}]" if ":" in host and not host.startswith("[") else host
        call_command(
            "runserver", f"{address}:{options['port']}", use_reloader=options["reload"]
        )

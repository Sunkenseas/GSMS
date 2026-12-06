from io import StringIO
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase


class CreateSuperuserTests(TestCase):
    def create_interactively(self, *usernames):
        with (
            patch("builtins.input", side_effect=usernames) as prompt,
            patch("getpass.getpass", return_value="tesT-Password-7!d3"),
        ):
            call_command(
                "createsuperuser",
                email="test-admin@example.com",
                stdin=Mock(isatty=Mock(return_value=True)),
                stdout=StringIO(),
                stderr=StringIO(),
            )
        return prompt

    def test_pressing_enter_creates_admin(self):
        prompt = self.create_interactively("")

        self.assertIn("'admin'", prompt.call_args.args[0])
        self.assertTrue(get_user_model().objects.get(username="admin").is_superuser)

    def test_existing_admin_requires_another_name(self):
        users = get_user_model().objects
        original = users.create_user("admin")
        prompt = self.create_interactively("", "another-admin")

        self.assertNotIn("leave blank", prompt.call_args_list[0].args[0])
        self.assertTrue(users.get(username="another-admin").is_superuser)
        original.refresh_from_db()
        self.assertFalse(original.is_superuser)

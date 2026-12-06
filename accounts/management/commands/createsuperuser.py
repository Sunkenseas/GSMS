from django.contrib.auth.management.commands.createsuperuser import Command as DjangoCommand


class Command(DjangoCommand):
    def handle(self, *args, **options):
        self.database = options["database"]
        return super().handle(*args, **options)

    def get_input_data(self, field, message, default=None):
        if field is self.username_field:
            username = "admin"
            error = self._validate_username(username, field.verbose_name, self.database)
            default = None if error else username
            message = self._get_input_message(field, default)
        return super().get_input_data(field, message, default)

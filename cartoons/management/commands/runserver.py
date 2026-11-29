"""
`python manage.py runserver`, plus: applies any pending database migrations first,
so a fresh checkout runs with just `pip install -r requirements.txt` + `runserver`.
"""
import os

from django.contrib.staticfiles.management.commands.runserver import Command as StaticRunserver
from django.core.management import call_command


class Command(StaticRunserver):
    def handle(self, *args, **options):
        if os.environ.get("RUN_MAIN") != "true":  # parent process only, not the auto-reloader child
            self.stdout.write("Applying database migrations (if any)…")
            call_command("migrate", interactive=False, verbosity=0)
        super().handle(*args, **options)

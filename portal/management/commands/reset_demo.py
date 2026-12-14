from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Disabled after the portal data moved to Django models."

    def handle(self, *args, **opts):
        raise CommandError(
            "reset_demo only resets the legacy JSON store and deletes uploaded files. "
            "It is disabled to protect the database-backed portal data."
        )

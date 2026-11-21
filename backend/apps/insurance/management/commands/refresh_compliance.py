from django.core.management.base import BaseCommand

from apps.insurance.lifecycle import refresh_compliance


class Command(BaseCommand):
    help = "Expire lapsed insurer licences, class authorisations, products and deals."

    def handle(self, *args, **options):
        refresh_compliance()
        self.stdout.write(self.style.SUCCESS("Compliance refresh complete."))

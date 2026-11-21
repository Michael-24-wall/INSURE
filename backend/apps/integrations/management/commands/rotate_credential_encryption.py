from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.audit.services import log_action

from ...crypto import is_decryptable, reencrypt
from ...models import Integration


class Command(BaseCommand):
    help = "Re-encrypt stored integration secrets with the current credential encryption key."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report how many records would change without writing anything.",
        )

    def handle(self, *args, **options):
        if settings.CREDENTIAL_ENCRYPTION_KEY in settings.INSECURE_CREDENTIAL_ENCRYPTION_KEYS:
            raise CommandError("Set a strong CREDENTIAL_ENCRYPTION_KEY before rotating secrets.")

        integrations = Integration.objects.exclude(
            credentials_encrypted="", webhook_secret_encrypted=""
        )
        updated = 0
        skipped = 0
        with transaction.atomic():
            for integration in integrations.select_for_update():
                fields = []
                for field in ("credentials_encrypted", "webhook_secret_encrypted"):
                    value = getattr(integration, field)
                    if not value:
                        continue
                    if not is_decryptable(value):
                        skipped += 1
                        continue
                    rotated = reencrypt(value)
                    if rotated != value:
                        setattr(integration, field, rotated)
                        fields.append(field)
                if fields:
                    if not options["dry_run"]:
                        integration.save(update_fields=fields)
                        log_action(
                            None,
                            "integration.credentials_reencrypted",
                            integration,
                            changes={"fields": fields},
                        )
                    updated += 1

        if options["dry_run"]:
            self.stdout.write(f"Dry run complete: {updated} integration(s) would be updated; {skipped} unreadable value(s) skipped.")
            return
        self.stdout.write(f"Rotated stored secrets for {updated} integration(s); {skipped} unreadable value(s) skipped.")
        self.stdout.write("No secret values were printed or modified outside the encrypted database fields.")

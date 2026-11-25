import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("policy_issuance", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="MultilineRenewalCase",
            fields=[
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("category_code", models.SlugField(db_index=True, max_length=60)),
                ("renewal_mode", models.CharField(db_index=True, max_length=40)),
                ("status", models.CharField(choices=[("new", "New"), ("contacted", "Contacted"), ("in_progress", "In Progress"), ("quote_sent", "Quote Sent"), ("completed", "Completed"), ("closed", "Closed")], db_index=True, default="new", max_length=20)),
                ("due_date", models.DateField(blank=True, null=True)),
                ("requested_start_date", models.DateField(blank=True, null=True)),
                ("requested_end_date", models.DateField(blank=True, null=True)),
                ("notes", models.TextField(blank=True)),
                ("context_snapshot", models.JSONField(blank=True, default=dict)),
                ("source_snapshot", models.JSONField(blank=True, default=dict)),
                ("reminder_sent_at", models.DateTimeField(blank=True, null=True)),
                ("quote_sent_at", models.DateTimeField(blank=True, null=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("assigned_to", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="assigned_multiline_renewal_cases", to=settings.AUTH_USER_MODEL)),
                ("category_profile", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="multiline_renewal_cases", to="product_catalog.categoryprofile")),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_multiline_renewal_cases", to=settings.AUTH_USER_MODEL)),
                ("customer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="multiline_renewal_customer_cases", to=settings.AUTH_USER_MODEL)),
                ("insurer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="multiline_renewal_cases", to="insurance.insurer")),
                ("renewed_policy", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="multiline_renewal_source", to="policy_issuance.multilinepolicy")),
                ("renewal_workflow", models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="multiline_renewal_case", to="application_workflows.applicationworkflow")),
                ("source_policy", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="multiline_renewal_cases", to="policy_issuance.multilinepolicy")),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["insurer", "status"], name="mlr_insurer_status_idx"),
                    models.Index(fields=["category_code", "status"], name="mlr_category_status_idx"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        condition=~models.Q(status__in=["completed", "closed"]),
                        fields=["source_policy"],
                        name="unique_active_multiline_renewal_case_per_policy",
                    )
                ],
            },
        ),
    ]

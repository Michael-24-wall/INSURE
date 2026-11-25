from django.db import migrations


def apply(apps, schema_editor):
    CategoryProfile = apps.get_model("product_catalog", "CategoryProfile")
    profile = CategoryProfile.objects.filter(stable_code="motor").first()
    if not profile:
        return
    supported = dict(profile.supported_configuration or {})
    lifecycle = dict(supported.get("lifecycle_workflow") or {})
    claim_types = list(lifecycle.get("claim_types") or [])
    if "windscreen" in claim_types:
        lifecycle["claim_types"] = [
            "windshield" if value == "windscreen" else value for value in claim_types
        ]
        supported["lifecycle_workflow"] = lifecycle
        profile.supported_configuration = supported
        profile.save(update_fields=["supported_configuration", "updated_at"])


def revert(apps, schema_editor):
    CategoryProfile = apps.get_model("product_catalog", "CategoryProfile")
    profile = CategoryProfile.objects.filter(stable_code="motor").first()
    if not profile:
        return
    supported = dict(profile.supported_configuration or {})
    lifecycle = dict(supported.get("lifecycle_workflow") or {})
    claim_types = list(lifecycle.get("claim_types") or [])
    if "windshield" in claim_types:
        lifecycle["claim_types"] = [
            "windscreen" if value == "windshield" else value for value in claim_types
        ]
        supported["lifecycle_workflow"] = lifecycle
        profile.supported_configuration = supported
        profile.save(update_fields=["supported_configuration", "updated_at"])


class Migration(migrations.Migration):
    dependencies = [
        ("product_catalog", "0003_category_lifecycle_publication"),
    ]

    operations = [migrations.RunPython(apply, revert)]

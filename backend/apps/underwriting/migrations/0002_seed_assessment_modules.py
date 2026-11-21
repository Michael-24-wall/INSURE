from django.db import migrations

from apps.underwriting.modules import CATEGORY_MODULES


def seed_assessment_modules(apps, schema_editor):
    category_model = apps.get_model("product_catalog", "CategoryProfile")
    module_model = apps.get_model("underwriting", "UnderwritingAssessmentModule")
    for stable_code, definition in CATEGORY_MODULES.items():
        category = category_model.objects.filter(stable_code=stable_code).first()
        if not category:
            continue
        module_model.objects.get_or_create(
            category_profile=category,
            version=1,
            defaults={"active": True, "definition": definition},
        )


def remove_assessment_modules(apps, schema_editor):
    apps.get_model("underwriting", "UnderwritingAssessmentModule").objects.filter(version=1).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("product_catalog", "0002_seed_category_registry"),
        ("underwriting", "0001_initial"),
    ]

    operations = [migrations.RunPython(seed_assessment_modules, remove_assessment_modules)]

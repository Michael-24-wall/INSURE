from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0006_alter_user_role"),
    ]

    operations = [
        migrations.AddField(
            model_name="emailverificationtoken",
            name="otp_hash",
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name="emailverificationtoken",
            name="otp_attempts",
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]

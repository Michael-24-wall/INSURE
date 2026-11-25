from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_emailverificationtoken_otp"),
    ]

    operations = [
        migrations.AddField(
            model_name="emailverificationtoken",
            name="otp_sent_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="emailverificationtoken",
            name="otp_expires_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]

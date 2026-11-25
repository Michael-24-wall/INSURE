import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('insurance', '0009_renewalcase'),
        ('payments', '0006_payment_dynamic_application'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='payment',
            name='insurer',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='direct_payments', to='insurance.insurer'),
        ),
        migrations.CreateModel(
            name='InsurerPaymentSetting',
            fields=[
                ('created_at', models.DateTimeField(auto_now_add=True, db_index=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('method', models.CharField(choices=[('mpesa', 'M-Pesa'), ('card', 'Card'), ('bank', 'Bank Transfer')], max_length=20)),
                ('status', models.CharField(choices=[('unverified', 'Unverified'), ('verified', 'Verified'), ('suspended', 'Suspended')], db_index=True, default='unverified', max_length=20)),
                ('enabled', models.BooleanField(default=True)),
                ('currency', models.CharField(default='KES', max_length=3)),
                ('paybill', models.CharField(blank=True, max_length=60)),
                ('bank', models.CharField(blank=True, max_length=120)),
                ('account', models.CharField(blank=True, max_length=120)),
                ('checkout_url', models.CharField(blank=True, max_length=255)),
                ('instructions', models.TextField(blank=True)),
                ('secret_reference', models.CharField(blank=True, max_length=120)),
                ('callback_url_hint', models.CharField(blank=True, max_length=255)),
                ('allowlist_documented', models.BooleanField(default=False)),
                ('verified_at', models.DateTimeField(blank=True, null=True)),
                ('insurer', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='payment_settings', to='insurance.insurer')),
                ('updated_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='updated_insurer_payment_settings', to=settings.AUTH_USER_MODEL)),
                ('verified_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='verified_insurer_payment_settings', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['insurer__display_name', 'method'],
            },
        ),
        migrations.AddField(
            model_name='payment',
            name='payment_setting',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='payments', to='payments.insurerpaymentsetting'),
        ),
        migrations.AddConstraint(
            model_name='insurerpaymentsetting',
            constraint=models.UniqueConstraint(fields=('insurer', 'method'), name='uniq_insurer_payment_method'),
        ),
    ]

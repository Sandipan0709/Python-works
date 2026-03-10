import django.db.models.deletion
from django.db import migrations, models
import uuid


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('datasets', '0001_initial'),
    ]

    operations = [
        migrations.CreateModel(
            name='AnalyticsResult',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('status', models.CharField(choices=[('pending','Pending'),('running','Running'),('completed','Completed'),('failed','Failed')], default='pending', max_length=20)),
                ('profile_data', models.JSONField(default=dict)),
                ('cleaning_report', models.JSONField(default=dict)),
                ('column_roles', models.JSONField(default=dict)),
                ('chart_data', models.JSONField(default=dict)),
                ('summary_stats', models.JSONField(default=dict)),
                ('processing_time_s', models.FloatField(default=0.0)),
                ('error_message', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('dataset', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='analytics_results', to='datasets.dataset')),
            ],
            options={'verbose_name': 'Analytics Result', 'verbose_name_plural': 'Analytics Results', 'ordering': ['-created_at']},
        ),
    ]

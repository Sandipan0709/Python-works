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
            name='Insight',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('insight_type', models.CharField(max_length=50)),
                ('title', models.CharField(max_length=255)),
                ('body', models.TextField()),
                ('value', models.FloatField(blank=True, null=True)),
                ('trend', models.CharField(blank=True, max_length=10)),
                ('color', models.CharField(default='secondary', max_length=20)),
                ('icon', models.CharField(default='info', max_length=50)),
                ('priority', models.IntegerField(default=0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('dataset', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='insights', to='datasets.dataset')),
            ],
            options={'verbose_name': 'Insight', 'verbose_name_plural': 'Insights', 'ordering': ['-priority', 'insight_type']},
        ),
    ]

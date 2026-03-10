from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('analytics', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='analyticsresult',
            name='ai_report',
            field=models.JSONField(default=dict),
        ),
    ]

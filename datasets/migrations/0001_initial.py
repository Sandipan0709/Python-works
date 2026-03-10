import datasets.models
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import uuid


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Dataset',
            fields=[
                ('id', models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ('name', models.CharField(max_length=255)),
                ('description', models.TextField(blank=True)),
                ('file', models.FileField(upload_to=datasets.models.dataset_upload_path)),
                ('original_filename', models.CharField(max_length=255)),
                ('file_type', models.CharField(choices=[('csv','CSV'),('xlsx','Excel'),('xls','Excel (Legacy)')], max_length=10)),
                ('file_size', models.BigIntegerField(default=0)),
                ('encoding', models.CharField(default='utf-8', max_length=20)),
                ('status', models.CharField(choices=[('pending','Pending'),('processing','Processing'),('ready','Ready'),('failed','Failed')], default='pending', max_length=20)),
                ('error_message', models.TextField(blank=True)),
                ('row_count', models.IntegerField(default=0)),
                ('column_count', models.IntegerField(default=0)),
                ('columns_metadata', models.JSONField(default=dict)),
                ('sample_data', models.JSONField(default=list)),
                ('missing_values_count', models.IntegerField(default=0)),
                ('duplicate_rows_count', models.IntegerField(default=0)),
                ('data_quality_score', models.FloatField(default=0.0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('processed_at', models.DateTimeField(blank=True, null=True)),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='datasets', to=settings.AUTH_USER_MODEL)),
            ],
            options={'verbose_name': 'Dataset', 'verbose_name_plural': 'Datasets', 'ordering': ['-created_at']},
        ),
        migrations.CreateModel(
            name='DatasetTag',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=50)),
                ('dataset', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='tags', to='datasets.dataset')),
            ],
        ),
        migrations.CreateModel(
            name='DatasetColumnMapping',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('column_name', models.CharField(max_length=255)),
                ('role', models.CharField(choices=[('date','Date/Time'),('revenue','Revenue/Amount'),('category','Category'),('product','Product'),('customer','Customer'),('quantity','Quantity'),('region','Region/Location'),('identifier','Identifier/ID'),('other','Other')], default='other', max_length=20)),
                ('display_name', models.CharField(blank=True, max_length=255)),
                ('is_confirmed', models.BooleanField(default=False)),
                ('dataset', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='column_mappings', to='datasets.dataset')),
            ],
        ),
        migrations.AddIndex(model_name='dataset', index=models.Index(fields=['owner', 'status'], name='datasets_dataset_owner_status_idx')),
        migrations.AddIndex(model_name='dataset', index=models.Index(fields=['created_at'], name='datasets_dataset_created_idx')),
        migrations.AlterUniqueTogether(name='datasettag', unique_together={('dataset', 'name')}),
        migrations.AlterUniqueTogether(name='datasetcolumnmapping', unique_together={('dataset', 'column_name')}),
    ]

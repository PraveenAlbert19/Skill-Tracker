from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('tracker', '0006_learningsession_coordinatorquestion'),
    ]

    operations = [
        migrations.AddField(
            model_name='learningsession',
            name='what_learned',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='learningsession',
            name='practical_work',
            field=models.TextField(blank=True),
        ),
    ]

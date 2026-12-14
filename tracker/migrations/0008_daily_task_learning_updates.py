from django.conf import settings
from django.db import migrations, models
import django.core.validators
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):
    dependencies = [
        ('tracker', '0007_learningsession_learning_outcomes'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='task',
            name='point_of_view',
            field=models.TextField(blank=True, help_text='Your personal approach, expectations or reason for learning this.'),
        ),
        migrations.AddField(
            model_name='learningsession',
            name='task',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='learning_sessions', to='tracker.task'),
        ),
        migrations.CreateModel(
            name='DailyTaskUpdate',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('update_date', models.DateField(default=django.utils.timezone.localdate)),
                ('progress_percent', models.PositiveSmallIntegerField(default=0, validators=[django.core.validators.MinValueValidator(0), django.core.validators.MaxValueValidator(100)])),
                ('point_of_view', models.TextField(blank=True, help_text='Your thoughts, understanding or reflection for this day.')),
                ('what_learned', models.TextField()),
                ('practical_work', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('task', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='daily_updates', to='tracker.task')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='daily_task_updates', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['-update_date', '-updated_at']},
        ),
        migrations.AddConstraint(
            model_name='dailytaskupdate',
            constraint=models.UniqueConstraint(fields=('task', 'update_date'), name='unique_daily_task_update'),
        ),
        migrations.AddField(
            model_name='coordinatorquestion',
            name='daily_update',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='coordinator_questions', to='tracker.dailytaskupdate'),
        ),
    ]

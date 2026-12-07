from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def create_learner_profiles(apps, schema_editor):
    app_label, model_name = settings.AUTH_USER_MODEL.split('.')
    User = apps.get_model(app_label, model_name)
    Profile = apps.get_model('tracker', 'Profile')
    db = schema_editor.connection.alias
    Profile.objects.using(db).bulk_create(
        [Profile(user_id=user_id, role='learner')
         for user_id in User.objects.using(db).values_list('pk', flat=True)],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):
    dependencies = [
        ('tracker', '0004_link_skills_to_courses'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Profile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('role', models.CharField(choices=[('learner', 'Learner'), ('coordinator', 'Coordinator')], default='learner', max_length=20)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='profile', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='CoordinatorAssignment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('coordinator', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='learner_assignments', to=settings.AUTH_USER_MODEL)),
                ('learner', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='coordinator_assignments', to=settings.AUTH_USER_MODEL)),
            ],
            options={'ordering': ['learner__username']},
        ),
        migrations.AddConstraint(
            model_name='coordinatorassignment',
            constraint=models.UniqueConstraint(fields=('coordinator', 'learner'), name='unique_coordinator_learner'),
        ),
        migrations.AddConstraint(
            model_name='coordinatorassignment',
            constraint=models.CheckConstraint(condition=~models.Q(('coordinator', models.F('learner'))), name='no_self_coordinator_assignment'),
        ),
        migrations.RunPython(create_learner_profiles, migrations.RunPython.noop),
    ]

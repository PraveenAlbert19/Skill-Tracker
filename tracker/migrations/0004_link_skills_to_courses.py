from django.db import migrations


def link_existing(apps, schema_editor):
    """Link skills that were created by enrolling (same name as a course)."""
    Skill, Course = apps.get_model('tracker', 'Skill'), apps.get_model('tracker', 'Course')
    for skill in Skill.objects.filter(course__isnull=True):
        course = Course.objects.filter(title__iexact=skill.name).first()
        if course:
            skill.course = course
            skill.save(update_fields=['course'])


class Migration(migrations.Migration):
    dependencies = [('tracker', '0003_skill_course')]
    operations = [migrations.RunPython(link_existing, migrations.RunPython.noop)]

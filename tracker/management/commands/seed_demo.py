from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from tracker.models import Activity, Course, Goal, Skill, Task


class Command(BaseCommand):
    help = 'Create a demo user (demo / demo12345) with sample skills, goals, tasks and activity.'

    def handle(self, *args, **opts):
        User.objects.filter(username='demo').delete()
        u = User.objects.create_user('demo', 'demo@example.com', 'demo12345')
        today, now = timezone.localdate(), timezone.now()
        d = lambda n: today + timedelta(days=n)

        data = [
            ('Python', 'programming', 3, 'completed', 'Core language, OOP, file handling.'),
            ('Django', 'web', 3, 'in_progress', 'Models, views, forms, auth, deployment.'),
            ('SQL & SQLite', 'database', 2, 'in_progress', 'Joins, indexes, query design.'),
            ('Data Structures', 'programming', 3, 'in_progress', 'Arrays, trees, graphs, complexity.'),
            ('JavaScript', 'web', 2, 'in_progress', 'DOM, fetch, async patterns.'),
            ('Git & GitHub', 'tools', 2, 'not_started', 'Branching, pull requests, workflows.'),
            ('Communication', 'soft', 1, 'not_started', 'Technical writing and presenting.'),
        ]
        s = {n: Skill.objects.create(user=u, name=n, category=c, priority=p, status=st, description=ds)
             for n, c, p, st, ds in data}

        for skill_name, slug in {'Python': 'python-programming', 'Git & GitHub': 'git-cicd'}.items():
            s[skill_name].course = Course.objects.filter(slug=slug).first()
            s[skill_name].save(update_fields=['course'])

        for sk, title, due, pr in [
            ('Django', 'Build a CRUD app with auth', 14, 60), ('Django', 'Learn Django REST basics', 30, 10),
            ('SQL & SQLite', 'Practice 50 join queries', 10, 45), ('Data Structures', 'Solve 40 array and tree problems', 21, 35),
            ('JavaScript', 'Build a fetch-based widget', 12, 70), ('Python', 'Finish OOP project', -5, 100),
        ]:
            Goal.objects.create(user=u, skill=s[sk], title=title, target_date=d(due), progress=pr)

        for sk, title, kind, due, done in [
            ('Django', 'Write model tests', 'daily', 0, False), ('Django', 'Read forms documentation', 'daily', 1, False),
            ('SQL & SQLite', 'Solve 5 SQL problems', 'daily', 0, True), ('Data Structures', 'Revise binary trees', 'weekly', 4, False),
            ('JavaScript', 'Build a to-do widget', 'weekly', 6, False), ('Git & GitHub', 'Complete a Git tutorial', 'weekly', 7, False),
            ('Python', 'Review decorators', 'daily', -1, True),
        ]:
            Task.objects.create(user=u, skill=s[sk], title=title, task_type=kind, deadline=d(due),
                                completed=done, completed_at=now if done else None)

        for days_ago, msg in [(6, 'Added skill: Python'), (5, 'Added skill: Django'), (4, 'Added goal: Build a CRUD app with auth'),
                              (3, 'Completed task: Review decorators'), (2, 'Updated skill: SQL & SQLite'),
                              (1, 'Goal "Solve 40 array and tree problems" is now 35%'), (0, 'Completed task: Solve 5 SQL problems')]:
            Activity.objects.create(user=u, message=msg, created_at=now - timedelta(days=days_ago))
        self.stdout.write(self.style.SUCCESS('Demo data ready. Log in as demo / demo12345'))

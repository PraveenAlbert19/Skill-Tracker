"""Privacy-conscious, bulk ORM analytics for the coordinator area."""
from collections import defaultdict
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Count, Max
from django.utils import timezone

from .models import Activity, Course, Enrollment, LabProgress, ModuleProgress, Skill, Task


def course_progress_map(user_ids, course_ids):
    """Return existing course progress formula for each (user_id, course_id).

    Progress is completed ModuleProgress rows plus fully completed labs, divided
    by the course's total modules and labs. A course with no items has 0 progress.
    """
    user_ids, course_ids = list(user_ids), list(course_ids)
    if not user_ids or not course_ids:
        return {}
    courses = Course.objects.filter(pk__in=course_ids).annotate(
        module_total=Count('modules', distinct=True),
        lab_total=Count('labs', distinct=True),
    )
    totals = {c.pk: c.module_total + c.lab_total for c in courses}
    result = defaultdict(int)
    module_counts = (ModuleProgress.objects.filter(user_id__in=user_ids, module__course_id__in=course_ids)
                     .values('user_id', 'module__course_id').annotate(n=Count('pk')))
    for row in module_counts:
        result[(row['user_id'], row['module__course_id'])] += row['n']
    lab_rows = LabProgress.objects.filter(user_id__in=user_ids, lab__course_id__in=course_ids).select_related('lab').only(
        'id', 'user_id', 'lab_id', 'done', 'lab__id', 'lab__steps', 'lab__course_id')
    for progress in lab_rows:
        if progress.is_complete:
            result[(progress.user_id, progress.lab.course_id)] += 1
    return {key: round(100 * value / totals.get(key[1], 0)) if totals.get(key[1], 0) else 0
            for key, value in result.items()}


def skill_progress_values(skills):
    """Return progress for prefetched skills without issuing per-skill queries."""
    skills = list(skills)
    user_ids = {skill.user_id for skill in skills}
    course_ids = {skill.course_id for skill in skills if skill.course_id}
    course_values = course_progress_map(user_ids, course_ids)
    values = {}
    for skill in skills:
        if skill.status == 'completed':
            value = 100
        else:
            goals, tasks = list(skill.goals.all()), list(skill.tasks.all())
            if goals:
                value = round(sum(goal.progress for goal in goals) / len(goals))
            elif skill.course_id:
                value = course_values.get((skill.user_id, skill.course_id), 0)
            elif tasks:
                value = round(100 * sum(task.completed for task in tasks) / len(tasks))
            else:
                value = 0
        values[skill.pk] = value
    return values


def overall_progress_map(users):
    """Calculate overall progress as the average of each learner's Skill.progress."""
    users = list(users)
    user_ids = [u.pk for u in users]
    skills = list(Skill.objects.filter(user_id__in=user_ids).select_related('course').prefetch_related('goals', 'tasks'))
    course_ids = {s.course_id for s in skills if s.course_id}
    course_values = course_progress_map(user_ids, course_ids)
    by_user = defaultdict(list)
    for skill in skills:
        if skill.status == 'completed':
            value = 100
        else:
            goals = list(skill.goals.all())
            tasks = list(skill.tasks.all())
            if goals:
                value = round(sum(g.progress for g in goals) / len(goals))
            elif skill.course_id:
                value = course_values.get((skill.user_id, skill.course_id), 0)
            elif tasks:
                value = round(100 * sum(t.completed for t in tasks) / len(tasks))
            else:
                value = 0
        by_user[skill.user_id].append(value)
    return {uid: round(sum(values) / len(values)) if values else 0 for uid, values in
            ((u.pk, by_user.get(u.pk, [])) for u in users)}


def learner_activity_map(user_ids):
    """Return the newest Activity timestamp for each requested learner."""
    rows = Activity.objects.filter(user_id__in=user_ids).values('user_id').annotate(last=Max('created_at'))
    return {row['user_id']: row['last'] for row in rows}


def overdue_task_map(user_ids):
    """Return counts of incomplete tasks whose deadlines are before today."""
    today = timezone.localdate()
    rows = Task.objects.filter(user_id__in=user_ids, completed=False, deadline__lt=today).values('user_id').annotate(n=Count('pk'))
    return {row['user_id']: row['n'] for row in rows}


def learner_risk(last_active, overdue_count, now=None):
    """A learner is at risk after 7 inactive days or with at least 3 overdue tasks."""
    now = now or timezone.now()
    inactive_days = getattr(settings, 'INACTIVE_DAYS', 7)
    inactive = last_active is None or last_active < now - timedelta(days=inactive_days)
    return inactive or overdue_count >= 3


def learner_rows(coordinator):
    """Build assigned learner rows with bulk activity, task and skill metrics."""
    users = list(get_user_model().objects.filter(
        coordinator_assignments__coordinator=coordinator).only('id', 'username').distinct().order_by('username'))
    ids = [u.pk for u in users]
    progress = overall_progress_map(users)
    activity = learner_activity_map(ids)
    overdue = overdue_task_map(ids)
    enrollments = (Enrollment.objects.filter(user_id__in=ids).select_related('course')
                   .values('user_id', 'course__title'))
    courses = defaultdict(list)
    for row in enrollments:
        courses[row['user_id']].append(row['course__title'])
    now = timezone.now()
    return [{
        'id': u.pk, 'username': u.username, 'progress': progress.get(u.pk, 0),
        'last_active': activity.get(u.pk), 'courses': courses.get(u.pk, []),
        'overdue': overdue.get(u.pk, 0),
        'at_risk': learner_risk(activity.get(u.pk), overdue.get(u.pk, 0), now),
    } for u in users]


def course_progress_for_user(user, course_ids):
    """Convenience wrapper for one learner's courses using the same bulk formula."""
    return course_progress_map([user.pk], course_ids)

from collections import Counter
from datetime import timedelta

from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from .analytics import course_progress_for_user, learner_rows, skill_progress_values
from .models import Activity, CoordinatorAssignment, Enrollment, Goal, LabProgress, ModuleProgress, Skill, Task, LearningSession, CoordinatorQuestion
from .permissions import coordinator_required, user_role


def coordinator_login(request):
    """Keep the legacy coordinator URL, but use the shared role-select login page."""
    if request.user.is_authenticated and user_role(request.user) == 'coordinator':
        return redirect('/coordinator/')
    return redirect('/login/?role=coordinator')


def _assigned_learner(coordinator, learner_id):
    assignment = get_object_or_404(
        CoordinatorAssignment.objects.select_related('learner').only('id', 'learner__id', 'learner__username'),
        coordinator=coordinator, learner_id=learner_id,
    )
    return assignment.learner


@require_GET
@coordinator_required
def learner_list(request):
    rows = learner_rows(request.user)
    return render(request, 'coordinator/learners.html', {'learners': rows, 'assigned_count': len(rows)})


@require_GET
@coordinator_required
def learner_detail(request, learner_id):
    learner = _assigned_learner(request.user, learner_id)
    skills = list(Skill.objects.filter(user=learner).select_related('course').prefetch_related('goals', 'tasks'))
    skill_values = skill_progress_values(skills)
    for skill in skills:
        skill.display_progress = skill_values.get(skill.pk, 0)
    overall = round(sum(skill_values.values()) / len(skill_values)) if skill_values else 0
    enrollments = list(Enrollment.objects.filter(user=learner).select_related('course').prefetch_related('course__modules', 'course__labs'))
    course_ids = [e.course_id for e in enrollments]
    course_values = course_progress_for_user(learner, course_ids)
    module_done = set(ModuleProgress.objects.filter(user=learner, module__course_id__in=course_ids).values_list('module_id', flat=True))
    lab_progress = {lp.lab_id: lp for lp in LabProgress.objects.filter(user=learner, lab__course_id__in=course_ids).select_related('lab').only(
        'id', 'user_id', 'lab_id', 'done', 'updated_at', 'lab__id', 'lab__steps', 'lab__course_id')}
    course_data = []
    for enrollment in enrollments:
        course = enrollment.course
        modules = [{'title': m.title, 'done': m.pk in module_done} for m in course.modules.all()]
        labs = []
        for lab in course.labs.all():
            lp = lab_progress.get(lab.pk)
            done = len(lp.done_set & set(range(lab.step_count))) if lp else 0
            labs.append({'title': lab.title, 'code': lab.code, 'done': done, 'total': lab.step_count})
        course_data.append({'course': course, 'progress': course_values.get((learner.pk, course.pk), 0),
                            'modules': modules, 'labs': labs})
    goals = Goal.objects.filter(user=learner).select_related('skill')
    tasks = list(Task.objects.filter(user=learner).select_related('skill'))
    activities = Activity.objects.filter(user=learner).only('id', 'message', 'created_at').order_by('-created_at')[:50]
    completed_tasks = [t for t in tasks if t.completed]
    on_time_rate = round(100 * sum(bool(t.completed_at and timezone.localtime(t.completed_at).date() <= t.deadline) for t in completed_tasks) / len(completed_tasks)) if completed_tasks else 0
    activity_rows = list(Activity.objects.filter(user=learner, created_at__gte=timezone.now() - timedelta(days=30)).values_list('created_at__date').order_by('created_at__date'))
    daily = Counter(row[0] for row in activity_rows)
    days = [timezone.localdate() - timedelta(days=i) for i in range(29, -1, -1)]
    charts = {
        'courses': {'labels': [d['course'].title for d in course_data], 'values': [d['progress'] for d in course_data]},
        'activity': {'labels': [d.strftime('%d %b') for d in days], 'values': [daily.get(d, 0) for d in days]},
    }
    return render(request, 'coordinator/learner_detail.html', {
        'learner': learner, 'overall': overall, 'skills': skills, 'courses': course_data,
        'goals': goals, 'tasks': tasks, 'activities': activities,
        'overdue_count': sum(t.is_overdue for t in tasks), 'completed_count': len(completed_tasks),
        'pending_count': sum(not t.completed for t in tasks), 'on_time_rate': on_time_rate,
        'charts': charts,\n        'learning_sessions': LearningSession.objects.filter(user=learner)[:40],\n        'questions': CoordinatorQuestion.objects.filter(learner=learner).select_related('coordinator')[:40],
    })


@require_GET
@coordinator_required
def overview(request):
    return redirect('/coordinator/')


def permission_denied(request, exception=None):
    return render(request, 'coordinator/403.html', status=403)


from django.contrib import messages
from django.views.decorators.http import require_POST


@require_POST
@coordinator_required
def ask_learner_question(request, learner_id):
    learner = _assigned_learner(request.user, learner_id)
    question_text = request.POST.get('question', '').strip()
    if not question_text:
        messages.error(request, 'Write a question before sending.')
    else:
        CoordinatorQuestion.objects.create(
            coordinator=request.user, learner=learner, question=question_text,
        )
        messages.success(request, f'Question sent to {learner.username}.')
    return redirect('coordinator:learner_detail', learner_id=learner.pk)

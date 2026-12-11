from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.contrib import messages

from .analytics import course_progress_for_user, learner_rows, skill_progress_values
from .models import CoordinatorAssignment, Enrollment, LabProgress, LearningSession, ModuleProgress, Skill, CoordinatorQuestion
from .permissions import coordinator_required, user_role


def coordinator_login(request):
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
    course_ids = [item.course_id for item in enrollments]
    course_values = course_progress_for_user(learner, course_ids)
    completed_module_ids = set(ModuleProgress.objects.filter(
        user=learner, module__course_id__in=course_ids
    ).values_list('module_id', flat=True))
    lab_progress = {
        item.lab_id: item for item in LabProgress.objects.filter(
            user=learner, lab__course_id__in=course_ids
        ).select_related('lab')
    }

    course_data = []
    module_total = module_done_count = lab_step_total = lab_step_done_count = 0
    for enrollment in enrollments:
        course = enrollment.course
        modules = []
        for module in course.modules.all():
            done = module.pk in completed_module_ids
            modules.append({'title': module.title, 'done': done})
            module_total += 1
            module_done_count += int(done)

        labs = []
        for lab in course.labs.all():
            progress = lab_progress.get(lab.pk)
            done = len(progress.done_set & set(range(lab.step_count))) if progress else 0
            labs.append({'title': lab.title, 'code': lab.code, 'done': done, 'total': lab.step_count})
            lab_step_total += lab.step_count
            lab_step_done_count += done

        course_data.append({
            'course': course,
            'progress': course_values.get((learner.pk, course.pk), 0),
            'modules': modules,
            'labs': labs,
        })

    sessions = list(LearningSession.objects.filter(user=learner)[:30])
    total_study_seconds = sum(session.duration_seconds for session in sessions if session.ended_at)
    hours, remainder = divmod(total_study_seconds, 3600)
    minutes = remainder // 60
    study_time = f'{hours}h {minutes}m' if hours else f'{minutes}m'
    completed_skills = sum(skill.status == 'completed' for skill in skills)

    return render(request, 'coordinator/learner_detail.html', {
        'learner': learner, 'overall': overall, 'skills': skills, 'courses': course_data,
        'completed_skills': completed_skills, 'module_done_count': module_done_count,
        'module_total': module_total, 'lab_step_done_count': lab_step_done_count,
        'lab_step_total': lab_step_total, 'study_time': study_time,
        'learning_sessions': sessions,
    })


@require_GET
@coordinator_required
def overview(request):
    return redirect('/coordinator/')


def permission_denied(request, exception=None):
    return render(request, 'coordinator/403.html', status=403)


@require_POST
@coordinator_required
def ask_learner_question(request, learner_id):
    learner = _assigned_learner(request.user, learner_id)
    question_text = request.POST.get('question', '').strip()
    if not question_text:
        messages.error(request, 'Write a question before sending.')
    else:
        CoordinatorQuestion.objects.create(coordinator=request.user, learner=learner, question=question_text)
        messages.success(request, f'Question sent to {learner.username}.')
    return redirect('coordinator:learner_detail', learner_id=learner.pk)

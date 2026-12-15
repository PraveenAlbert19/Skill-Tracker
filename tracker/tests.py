from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Activity, Goal, Skill, Task


class Base(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('a', 'a@x.com', 'pass12345!')
        self.o = User.objects.create_user('b', 'b@x.com', 'pass12345!')
        self.client.login(username='a', password='pass12345!')
        self.tomorrow = timezone.localdate() + timedelta(days=1)


class AuthTests(Base):
    def test_register_and_login(self):
        self.client.logout()
        r = self.client.post(reverse('register'), {'username': 'new', 'email': 'n@x.com',
                                                   'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99'})
        self.assertRedirects(r, reverse('dashboard'))
        self.assertTrue(User.objects.get(username='new').check_password('Str0ng-pass-99'))

    def test_login_required(self):
        self.client.logout()
        for name in ('dashboard', 'skills', 'goals', 'tasks', 'progress'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_logout(self):
        self.client.post(reverse('logout'))
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)


    
@override_settings(JOSTEL_COORDINATOR_SECRET='JOSTEL-COORD-2026')
class CoordinatorAccessCodeTests(TestCase):
    def test_coordinator_registration_requires_correct_code(self):
        response = self.client.post(reverse('register'), {
            'username': 'newcoordinator', 'email': 'coordinator@example.com',
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99',
            'account_type': 'coordinator', 'coordinator_access_code': 'JOSTEL-COORD-2026',
        })
        self.assertRedirects(response, '/coordinator/', fetch_redirect_response=False)
        user = User.objects.get(username='newcoordinator')
        self.assertEqual(user.profile.role, 'coordinator')
        self.assertTrue(user.check_password('Str0ng-pass-99'))

    def test_wrong_code_does_not_create_coordinator(self):
        response = self.client.post(reverse('register'), {
            'username': 'badcoordinator', 'email': 'bad@example.com',
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99',
            'account_type': 'coordinator', 'coordinator_access_code': 'wrong-code',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='badcoordinator').exists())

    def test_coordinator_login_requires_correct_code(self):
        user = User.objects.create_user('coordinator', 'c@example.com', 'Str0ng-pass-99')
        user.profile.role = 'coordinator'
        user.profile.save(update_fields=['role'])
        bad = self.client.post(reverse('login'), {
            'username': 'coordinator', 'password': 'Str0ng-pass-99',
            'account_type': 'coordinator', 'coordinator_access_code': 'wrong',
        })
        self.assertEqual(bad.status_code, 200)
        self.assertFalse(self.client.session.get('_auth_user_id'))
        good = self.client.post(reverse('login'), {
            'username': 'coordinator', 'password': 'Str0ng-pass-99',
            'account_type': 'coordinator', 'coordinator_access_code': 'JOSTEL-COORD-2026',
        })
        self.assertRedirects(good, '/coordinator/', fetch_redirect_response=False)

    @override_settings(JOSTEL_COORDINATOR_SECRET='')
    def test_signup_fails_closed_when_code_is_not_configured(self):
        response = self.client.post(reverse('register'), {
            'username': 'disabledcoordinator', 'email': 'disabled@example.com',
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99',
            'account_type': 'coordinator', 'coordinator_access_code': 'anything',
        })
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='disabledcoordinator').exists())


class CrudTests(Base):
    def test_skill_crud(self):
        self.client.post(reverse('skill_add'), {'name': 'Rust', 'category': 'programming', 'priority': 2, 'status': 'not_started'})
        s = Skill.objects.get(name='Rust', user=self.u)
        self.client.post(reverse('skill_edit', args=[s.pk]), {'name': 'Rust', 'category': 'programming', 'priority': 3, 'status': 'in_progress'})
        s.refresh_from_db()
        self.assertEqual((s.priority, s.status), (3, 'in_progress'))
        self.client.post(reverse('skill_delete', args=[s.pk]))
        self.assertFalse(Skill.objects.filter(pk=s.pk).exists())
        self.assertTrue(Activity.objects.filter(user=self.u, message__startswith='Deleted skill').exists())

    def test_duplicate_skill_rejected(self):
        Skill.objects.create(user=self.u, name='Go')
        r = self.client.post(reverse('skill_add'), {'name': 'go', 'category': 'other', 'priority': 1, 'status': 'not_started'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Skill.objects.filter(user=self.u).count(), 1)

    def test_goal_and_task_flow(self):
        s = Skill.objects.create(user=self.u, name='Go')
        self.client.post(reverse('goal_add'), {'skill': s.pk, 'title': 'Tour', 'target_date': self.tomorrow, 'progress': 10})
        g = Goal.objects.get(user=self.u)
        self.client.post(reverse('goal_progress', args=[g.pk]), {'progress': 100})
        g.refresh_from_db()
        self.assertTrue(g.is_completed)
        self.client.post(reverse('goal_progress', args=[g.pk]), {'progress': 150})
        g.refresh_from_db()
        self.assertEqual(g.progress, 100)
        self.client.post(reverse('task_add'), {'title': 'Read', 'skill': s.pk, 'task_type': 'daily', 'deadline': self.tomorrow})
        t = Task.objects.get(user=self.u)
        self.client.post(reverse('task_mark_complete', args=[t.pk]))
        t.refresh_from_db()
        self.assertTrue(t.completed and t.completed_at)

    def test_past_deadline_rejected(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        self.client.post(reverse('task_add'), {'title': 'Old', 'task_type': 'daily', 'deadline': yesterday})
        self.assertEqual(Task.objects.count(), 0)


class OwnershipTests(Base):
    def test_cannot_touch_other_users_data(self):
        s = Skill.objects.create(user=self.o, name='Secret')
        t = Task.objects.create(user=self.o, title='T', deadline=self.tomorrow)
        g = Goal.objects.create(user=self.o, skill=s, title='G', target_date=self.tomorrow)
        self.assertEqual(self.client.get(reverse('skill_edit', args=[s.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('skill_delete', args=[s.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('task_mark_complete', args=[t.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('goal_progress', args=[g.pk]), {'progress': 5}).status_code, 404)
        self.assertNotContains(self.client.get(reverse('skills')), 'Secret')

    def test_skill_dropdown_limited_to_own_skills(self):
        Skill.objects.create(user=self.o, name='Hidden')
        self.assertNotContains(self.client.get(reverse('task_add')), 'Hidden')


class ProgressTests(Base):
    def test_progress_rules(self):
        s = Skill.objects.create(user=self.u, name='X', status='in_progress')
        self.assertEqual(s.progress, 0)
        Task.objects.create(user=self.u, skill=s, title='1', deadline=self.tomorrow, completed=True)
        Task.objects.create(user=self.u, skill=s, title='2', deadline=self.tomorrow)
        self.assertEqual(Skill.objects.get(pk=s.pk).progress, 50)
        Goal.objects.create(user=self.u, skill=s, title='a', target_date=self.tomorrow, progress=20)
        Goal.objects.create(user=self.u, skill=s, title='b', target_date=self.tomorrow, progress=60)
        self.assertEqual(Skill.objects.get(pk=s.pk).progress, 40)
        s.status = 'completed'
        self.assertEqual(s.progress, 100)

    def test_dashboard_uses_real_data_and_empty_state(self):
        self.assertContains(self.client.get(reverse('dashboard')), 'Add your first skill')
        call_command('seed_demo', verbosity=0)
        self.client.login(username='demo', password='demo12345')
        r = self.client.get(reverse('dashboard'))
        self.assertEqual(r.context['total'], 7)
        self.assertEqual(r.context['counts']['completed'], 1)
        for name in ('progress', 'skills', 'goals', 'tasks'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)


class CreateLoginTests(TestCase):
    def test_create_login_command(self):
        call_command('create_login', 'student1', password='Str0ng-pass-99', verbosity=0)
        self.assertTrue(self.client.login(username='student1', password='Str0ng-pass-99'))
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command('create_login', 'student1', password='Str0ng-pass-99')
        with self.assertRaises(CommandError):
            call_command('create_login', 'weak', password='123')


class LearningTests(Base):
    def test_content_seeded_and_pages_load(self):
        from .models import Course, Lab
        self.assertGreaterEqual(Course.objects.count(), 6)
        c, lab = Course.objects.first(), Lab.objects.first()
        for url in (reverse('courses'), reverse('labs'), reverse('roadmap'), reverse('course_detail', args=[c.slug]),
                    reverse('lab_detail', args=[lab.code]), reverse('labs') + '?tag=Linux', reverse('courses') + '?category=Cloud'):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_enroll_creates_skill_once(self):
        from .models import Course, Enrollment
        c = Course.objects.get(slug='docker-containers')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        self.client.post(reverse('course_enroll', args=[c.slug]))
        self.assertEqual(Enrollment.objects.filter(user=self.u).count(), 1)
        self.assertEqual(Skill.objects.filter(user=self.u, name=c.title).count(), 1)

    def test_lab_steps_drive_course_progress(self):
        from .models import Course, Lab
        lab = Lab.objects.get(code='GIT-L01')
        for i in range(lab.step_count):
            self.client.post(reverse('lab_step', args=[lab.code, i]))
        self.assertEqual(lab.progress_for(self.u), (lab.step_count, lab.step_count))
        c = Course.objects.get(slug='git-cicd')
        expected = round(100 * 1 / (c.modules.count() + c.labs.count()))
        self.assertEqual(c.progress_for(self.u), expected)
        self.client.post(reverse('lab_step', args=[lab.code, 0]))  # toggles off
        self.assertEqual(lab.progress_for(self.u)[0], lab.step_count - 1)
        self.assertEqual(self.client.post(reverse('lab_step', args=[lab.code, 99])).status_code, 302)

    def test_module_toggle_and_safe_redirect(self):
        from .models import Module, ModuleProgress
        m = Module.objects.first()
        r = self.client.post(reverse('module_toggle', args=[m.pk]), {'next': 'https://evil.example/'})
        self.assertEqual(r.url, f"{reverse('roadmap')}#mod-{m.pk}")
        self.assertTrue(ModuleProgress.objects.filter(user=self.u, module=m).exists())
        self.client.post(reverse('module_toggle', args=[m.pk]))
        self.assertFalse(ModuleProgress.objects.filter(user=self.u, module=m).exists())

    def test_progress_is_per_user(self):
        from .models import Lab
        lab = Lab.objects.first()
        self.client.post(reverse('lab_step', args=[lab.code, 0]))
        self.assertEqual(lab.progress_for(self.o)[0], 0)

    def test_pdfs(self):
        from .models import Course, Lab
        for url in (reverse('lab_pdf', args=[Lab.objects.first().code]), reverse('course_pdf', args=[Course.objects.first().slug])):
            r = self.client.get(url)
            self.assertEqual(r['Content-Type'], 'application/pdf')
            self.assertTrue(r.content.startswith(b'%PDF'))

    def test_login_required_for_learning_pages(self):
        self.client.logout()
        for name in ('courses', 'labs', 'roadmap'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)



class LearningJournalEntryTests(Base):
    def test_completed_session_can_save_learning_and_practical_notes(self):
        from .models import LearningSession
        session = LearningSession.objects.create(
            user=self.u, topic='Django forms',
            started_at=timezone.now() - timedelta(minutes=25),
            ended_at=timezone.now(), duration_seconds=1500,
        )
        response = self.client.post(reverse('learning_session_update', args=[session.pk]), {
            'what_learned': 'How ModelForms validate submitted data.',
            'practical_work': 'Built and tested a registration form.',
        })
        self.assertRedirects(response, reverse('learning_hub'))
        session.refresh_from_db()
        self.assertEqual(session.what_learned, 'How ModelForms validate submitted data.')
        self.assertEqual(session.practical_work, 'Built and tested a registration form.')

    def test_cannot_edit_another_users_learning_session(self):
        from .models import LearningSession
        session = LearningSession.objects.create(
            user=self.o, topic='Private topic', ended_at=timezone.now(),
        )
        response = self.client.post(reverse('learning_session_update', args=[session.pk]), {
            'what_learned': 'Attempted edit',
        })
        self.assertEqual(response.status_code, 404)
        session.refresh_from_db()
        self.assertEqual(session.what_learned, '')


class SkillCourseLinkTests(Base):
    def test_skill_form_with_course_links_and_enrolls_without_duplicates(self):
        from .models import Course, Enrollment
        c = Course.objects.get(slug='docker-containers')
        self.client.post(reverse('skill_add'), {'course': c.pk, 'name': 'Docker', 'category': 'tools', 'priority': 2, 'status': 'not_started'})
        s = Skill.objects.get(user=self.u, name='Docker')
        self.assertEqual(s.course, c)
        self.assertEqual(s.status, 'in_progress')
        self.assertTrue(Enrollment.objects.filter(user=self.u, course=c).exists())
        self.assertEqual(Skill.objects.filter(user=self.u).count(), 1)

    def test_enroll_links_skill_and_skill_list_opens_course(self):
        from .models import Course
        c = Course.objects.get(slug='python-programming')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        self.assertEqual(Skill.objects.get(user=self.u, name=c.title).course, c)
        self.assertContains(self.client.get(reverse('skills')), reverse('course_detail', args=[c.slug]))

    def test_name_match_links_without_explicit_course(self):
        from .models import Course
        c = Course.objects.get(slug='aws-cloud')
        Skill.objects.create(user=self.u, name='aws cloud fundamentals')
        self.assertContains(self.client.get(reverse('skills')), reverse('course_detail', args=[c.slug]))

    def test_unlinked_skill_has_no_course_link(self):
        Skill.objects.create(user=self.u, name='Origami')
        r = self.client.get(reverse('skills'))
        self.assertContains(r, 'No linked course')

    def test_linked_skill_progress_follows_course(self):
        from .models import Lab, Course
        c = Course.objects.get(slug='git-cicd')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        lab = Lab.objects.get(code='GIT-L01')
        for i in range(lab.step_count):
            self.client.post(reverse('lab_step', args=[lab.code, i]))
        s = Skill.objects.get(user=self.u, course=c)
        self.assertEqual(s.progress, c.progress_for(self.u))
        self.assertGreater(s.progress, 0)

    def test_form_titles(self):
        t = Task.objects.create(user=self.u, title='T', deadline=self.tomorrow)
        self.assertContains(self.client.get(reverse('task_edit', args=[t.pk])), 'Edit task')
        self.assertContains(self.client.get(reverse('task_add')), 'Add task')


class CourseMatchTests(Base):
    def test_prefix_match_is_unique_only(self):
        from .models import Course
        from .views import match_course
        courses = list(Course.objects.all())
        self.assertEqual(match_course('Python', courses).slug, 'python-programming')
        self.assertEqual(match_course('docker', courses).slug, 'docker-containers')
        self.assertIsNone(match_course('Network Based', courses))
        self.assertIsNone(match_course('Go', courses))


class CourseSkillSyncTests(Base):
    def test_finishing_course_and_unticking_module_syncs_skill_status(self):
        from .models import Course, Module, Lab, ModuleProgress
        c = Course.objects.get(slug='git-cicd')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        skill = Skill.objects.get(user=self.u, course=c)
        for module in c.modules.all():
            self.client.post(reverse('module_toggle', args=[module.pk]))
        for lab in c.labs.all():
            for idx in range(lab.step_count):
                self.client.post(reverse('lab_step', args=[lab.code, idx]))
        skill.refresh_from_db()
        self.assertEqual(c.progress_for(self.u), 100)
        self.assertEqual(skill.status, 'completed')
        first_module = c.modules.first()
        self.client.post(reverse('module_toggle', args=[first_module.pk]))
        skill.refresh_from_db()
        self.assertEqual(skill.status, 'in_progress')

    def test_dashboard_counts_completed_course_linked_skill(self):
        from .models import Course, Module
        c = Course.objects.get(slug='git-cicd')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        for module in c.modules.all():
            self.client.post(reverse('module_toggle', args=[module.pk]))
        from .models import Lab
        for lab in c.labs.all():
            for idx in range(lab.step_count):
                self.client.post(reverse('lab_step', args=[lab.code, idx]))
        response = self.client.get(reverse('dashboard'))
        self.assertGreaterEqual(response.context['counts']['completed'], 1)

    def test_manual_completed_skill_is_not_demoted_on_read(self):
        from .models import Course
        course = Course.objects.get(slug='git-cicd')
        skill = Skill.objects.create(user=self.u, course=course, name='Manual completion', status='completed')
        self.client.get(reverse('skills'))
        self.client.get(reverse('dashboard'))
        skill.refresh_from_db()
        self.assertEqual(skill.status, 'completed')

    def test_course_options_include_category_and_module_redirect_anchor(self):
        from .models import Course, Module
        c = Course.objects.get(slug='docker-containers')
        response = self.client.get(reverse('skill_add'))
        self.assertContains(response, f'data-category="{c.skill_category}"')
        module = c.modules.first()
        result = self.client.post(reverse('module_toggle', args=[module.pk]), {'next': reverse('roadmap')})
        self.assertTrue(result.url.endswith(f'#mod-{module.pk}'))

    def test_completed_lab_step_check_css_exists(self):
        from pathlib import Path
        css_path = Path(__file__).resolve().parent / 'static' / 'tracker' / 'css' / 'style.css'
        self.assertIn('.steps li.done .check{background:var(--g-green)', css_path.read_text())



class DailyTaskLearningFlowTests(Base):
    def test_task_stays_open_until_explicit_completion_and_daily_history_is_saved(self):
        from .models import DailyTaskUpdate
        task = Task.objects.create(
            user=self.u, title='Learn AWS S3', deadline=self.tomorrow,
            point_of_view='I want to understand private object storage.',
        )
        response = self.client.post(reverse('task_daily_update', args=[task.pk]), {
            'update_date': timezone.localdate().isoformat(),
            'progress_percent': '20',
            'point_of_view': 'The console was new to me.',
            'what_learned': 'Buckets store objects and have access controls.',
            'practical_work': 'Created a test bucket.',
        })
        self.assertRedirects(response, reverse('task_detail', args=[task.pk]))
        task.refresh_from_db()
        self.assertFalse(task.completed)
        entry = DailyTaskUpdate.objects.get(task=task)
        self.assertEqual(entry.progress_percent, 20)
        self.assertEqual(entry.what_learned, 'Buckets store objects and have access controls.')
        self.assertContains(self.client.get(reverse('task_detail', args=[task.pk])), 'Created a test bucket.')

    def test_daily_entry_is_updated_not_duplicated_for_same_date(self):
        from .models import DailyTaskUpdate
        task = Task.objects.create(user=self.u, title='Study Git', deadline=self.tomorrow)
        payload = {
            'update_date': timezone.localdate().isoformat(),
            'progress_percent': '10', 'what_learned': 'First draft',
        }
        self.client.post(reverse('task_daily_update', args=[task.pk]), payload)
        payload.update(progress_percent='25', what_learned='Updated explanation')
        self.client.post(reverse('task_daily_update', args=[task.pk]), payload)
        self.assertEqual(DailyTaskUpdate.objects.filter(task=task).count(), 1)
        self.assertEqual(DailyTaskUpdate.objects.get(task=task).progress_percent, 25)

    def test_timer_session_can_be_linked_to_task(self):
        from .models import LearningSession
        task = Task.objects.create(user=self.u, title='Practise Python', deadline=self.tomorrow)
        response = self.client.post(reverse('learning_session_start'), {'task': task.pk})
        self.assertRedirects(response, reverse('task_detail', args=[task.pk]))
        session = LearningSession.objects.get(user=self.u, ended_at__isnull=True)
        self.assertEqual(session.task, task)
        self.assertEqual(session.topic, task.title)

    def test_cannot_save_future_daily_update(self):
        from .models import DailyTaskUpdate
        task = Task.objects.create(user=self.u, title='Study safely', deadline=self.tomorrow)
        future = timezone.localdate() + timedelta(days=1)
        self.client.post(reverse('task_daily_update', args=[task.pk]), {
            'update_date': future.isoformat(), 'progress_percent': 5, 'what_learned': 'Future note',
        })
        self.assertFalse(DailyTaskUpdate.objects.filter(task=task).exists())


class SharedEmailRegistrationTests(TestCase):
    @override_settings(JOSTEL_COORDINATOR_SECRET='JOSTEL-COORD-2026')
    def test_learner_and_coordinator_can_share_one_email(self):
        shared_email = 'shared@example.com'
        learner_response = self.client.post(reverse('register'), {
            'username': 'shared_learner', 'email': shared_email,
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99',
            'account_type': 'learner',
        })
        self.assertRedirects(learner_response, reverse('dashboard'))
        self.client.logout()
        coordinator_response = self.client.post(reverse('register'), {
            'username': 'shared_coordinator', 'email': shared_email,
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99',
            'account_type': 'coordinator', 'coordinator_access_code': 'JOSTEL-COORD-2026',
        })
        self.assertRedirects(coordinator_response, '/coordinator/', fetch_redirect_response=False)
        self.assertEqual(User.objects.filter(email=shared_email).count(), 2)


class CrudTests(Base):
    def test_skill_crud(self):
        self.client.post(reverse('skill_add'), {'name': 'Rust', 'category': 'programming', 'priority': 2, 'status': 'not_started'})
        s = Skill.objects.get(name='Rust', user=self.u)
        self.client.post(reverse('skill_edit', args=[s.pk]), {'name': 'Rust', 'category': 'programming', 'priority': 3, 'status': 'in_progress'})
        s.refresh_from_db()
        self.assertEqual((s.priority, s.status), (3, 'in_progress'))
        self.client.post(reverse('skill_delete', args=[s.pk]))
        self.assertFalse(Skill.objects.filter(pk=s.pk).exists())
        self.assertTrue(Activity.objects.filter(user=self.u, message__startswith='Deleted skill').exists())

    def test_duplicate_skill_rejected(self):
        Skill.objects.create(user=self.u, name='Go')
        r = self.client.post(reverse('skill_add'), {'name': 'go', 'category': 'other', 'priority': 1, 'status': 'not_started'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Skill.objects.filter(user=self.u).count(), 1)

    def test_goal_and_task_flow(self):
        s = Skill.objects.create(user=self.u, name='Go')
        self.client.post(reverse('goal_add'), {'skill': s.pk, 'title': 'Tour', 'target_date': self.tomorrow, 'progress': 10})
        g = Goal.objects.get(user=self.u)
        self.client.post(reverse('goal_progress', args=[g.pk]), {'progress': 100})
        g.refresh_from_db()
        self.assertTrue(g.is_completed)
        self.client.post(reverse('goal_progress', args=[g.pk]), {'progress': 150})
        g.refresh_from_db()
        self.assertEqual(g.progress, 100)
        self.client.post(reverse('task_add'), {'title': 'Read', 'skill': s.pk, 'task_type': 'daily', 'deadline': self.tomorrow})
        t = Task.objects.get(user=self.u)
        self.client.post(reverse('task_mark_complete', args=[t.pk]))
        t.refresh_from_db()
        self.assertTrue(t.completed and t.completed_at)

    def test_past_deadline_rejected(self):
        yesterday = timezone.localdate() - timedelta(days=1)
        self.client.post(reverse('task_add'), {'title': 'Old', 'task_type': 'daily', 'deadline': yesterday})
        self.assertEqual(Task.objects.count(), 0)


class OwnershipTests(Base):
    def test_cannot_touch_other_users_data(self):
        s = Skill.objects.create(user=self.o, name='Secret')
        t = Task.objects.create(user=self.o, title='T', deadline=self.tomorrow)
        g = Goal.objects.create(user=self.o, skill=s, title='G', target_date=self.tomorrow)
        self.assertEqual(self.client.get(reverse('skill_edit', args=[s.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('skill_delete', args=[s.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('task_mark_complete', args=[t.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse('goal_progress', args=[g.pk]), {'progress': 5}).status_code, 404)
        self.assertNotContains(self.client.get(reverse('skills')), 'Secret')

    def test_skill_dropdown_limited_to_own_skills(self):
        Skill.objects.create(user=self.o, name='Hidden')
        self.assertNotContains(self.client.get(reverse('task_add')), 'Hidden')


class ProgressTests(Base):
    def test_progress_rules(self):
        s = Skill.objects.create(user=self.u, name='X', status='in_progress')
        self.assertEqual(s.progress, 0)
        Task.objects.create(user=self.u, skill=s, title='1', deadline=self.tomorrow, completed=True)
        Task.objects.create(user=self.u, skill=s, title='2', deadline=self.tomorrow)
        self.assertEqual(Skill.objects.get(pk=s.pk).progress, 50)
        Goal.objects.create(user=self.u, skill=s, title='a', target_date=self.tomorrow, progress=20)
        Goal.objects.create(user=self.u, skill=s, title='b', target_date=self.tomorrow, progress=60)
        self.assertEqual(Skill.objects.get(pk=s.pk).progress, 40)
        s.status = 'completed'
        self.assertEqual(s.progress, 100)

    def test_dashboard_uses_real_data_and_empty_state(self):
        self.assertContains(self.client.get(reverse('dashboard')), 'Add your first skill')
        call_command('seed_demo', verbosity=0)
        self.client.login(username='demo', password='demo12345')
        r = self.client.get(reverse('dashboard'))
        self.assertEqual(r.context['total'], 7)
        self.assertEqual(r.context['counts']['completed'], 1)
        for name in ('progress', 'skills', 'goals', 'tasks'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200)


class CreateLoginTests(TestCase):
    def test_create_login_command(self):
        call_command('create_login', 'student1', password='Str0ng-pass-99', verbosity=0)
        self.assertTrue(self.client.login(username='student1', password='Str0ng-pass-99'))
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command('create_login', 'student1', password='Str0ng-pass-99')
        with self.assertRaises(CommandError):
            call_command('create_login', 'weak', password='123')


class LearningTests(Base):
    def test_content_seeded_and_pages_load(self):
        from .models import Course, Lab
        self.assertGreaterEqual(Course.objects.count(), 6)
        c, lab = Course.objects.first(), Lab.objects.first()
        for url in (reverse('courses'), reverse('labs'), reverse('roadmap'), reverse('course_detail', args=[c.slug]),
                    reverse('lab_detail', args=[lab.code]), reverse('labs') + '?tag=Linux', reverse('courses') + '?category=Cloud'):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_enroll_creates_skill_once(self):
        from .models import Course, Enrollment
        c = Course.objects.get(slug='docker-containers')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        self.client.post(reverse('course_enroll', args=[c.slug]))
        self.assertEqual(Enrollment.objects.filter(user=self.u).count(), 1)
        self.assertEqual(Skill.objects.filter(user=self.u, name=c.title).count(), 1)

    def test_lab_steps_drive_course_progress(self):
        from .models import Course, Lab
        lab = Lab.objects.get(code='GIT-L01')
        for i in range(lab.step_count):
            self.client.post(reverse('lab_step', args=[lab.code, i]))
        self.assertEqual(lab.progress_for(self.u), (lab.step_count, lab.step_count))
        c = Course.objects.get(slug='git-cicd')
        expected = round(100 * 1 / (c.modules.count() + c.labs.count()))
        self.assertEqual(c.progress_for(self.u), expected)
        self.client.post(reverse('lab_step', args=[lab.code, 0]))  # toggles off
        self.assertEqual(lab.progress_for(self.u)[0], lab.step_count - 1)
        self.assertEqual(self.client.post(reverse('lab_step', args=[lab.code, 99])).status_code, 302)

    def test_module_toggle_and_safe_redirect(self):
        from .models import Module, ModuleProgress
        m = Module.objects.first()
        r = self.client.post(reverse('module_toggle', args=[m.pk]), {'next': 'https://evil.example/'})
        self.assertEqual(r.url, f"{reverse('roadmap')}#mod-{m.pk}")
        self.assertTrue(ModuleProgress.objects.filter(user=self.u, module=m).exists())
        self.client.post(reverse('module_toggle', args=[m.pk]))
        self.assertFalse(ModuleProgress.objects.filter(user=self.u, module=m).exists())

    def test_progress_is_per_user(self):
        from .models import Lab
        lab = Lab.objects.first()
        self.client.post(reverse('lab_step', args=[lab.code, 0]))
        self.assertEqual(lab.progress_for(self.o)[0], 0)

    def test_pdfs(self):
        from .models import Course, Lab
        for url in (reverse('lab_pdf', args=[Lab.objects.first().code]), reverse('course_pdf', args=[Course.objects.first().slug])):
            r = self.client.get(url)
            self.assertEqual(r['Content-Type'], 'application/pdf')
            self.assertTrue(r.content.startswith(b'%PDF'))

    def test_login_required_for_learning_pages(self):
        self.client.logout()
        for name in ('courses', 'labs', 'roadmap'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)



class LearningJournalEntryTests(Base):
    def test_completed_session_can_save_learning_and_practical_notes(self):
        from .models import LearningSession
        session = LearningSession.objects.create(
            user=self.u, topic='Django forms',
            started_at=timezone.now() - timedelta(minutes=25),
            ended_at=timezone.now(), duration_seconds=1500,
        )
        response = self.client.post(reverse('learning_session_update', args=[session.pk]), {
            'what_learned': 'How ModelForms validate submitted data.',
            'practical_work': 'Built and tested a registration form.',
        })
        self.assertRedirects(response, reverse('learning_hub'))
        session.refresh_from_db()
        self.assertEqual(session.what_learned, 'How ModelForms validate submitted data.')
        self.assertEqual(session.practical_work, 'Built and tested a registration form.')

    def test_cannot_edit_another_users_learning_session(self):
        from .models import LearningSession
        session = LearningSession.objects.create(
            user=self.o, topic='Private topic', ended_at=timezone.now(),
        )
        response = self.client.post(reverse('learning_session_update', args=[session.pk]), {
            'what_learned': 'Attempted edit',
        })
        self.assertEqual(response.status_code, 404)
        session.refresh_from_db()
        self.assertEqual(session.what_learned, '')


class SkillCourseLinkTests(Base):
    def test_skill_form_with_course_links_and_enrolls_without_duplicates(self):
        from .models import Course, Enrollment
        c = Course.objects.get(slug='docker-containers')
        self.client.post(reverse('skill_add'), {'course': c.pk, 'name': 'Docker', 'category': 'tools', 'priority': 2, 'status': 'not_started'})
        s = Skill.objects.get(user=self.u, name='Docker')
        self.assertEqual(s.course, c)
        self.assertEqual(s.status, 'in_progress')
        self.assertTrue(Enrollment.objects.filter(user=self.u, course=c).exists())
        self.assertEqual(Skill.objects.filter(user=self.u).count(), 1)

    def test_enroll_links_skill_and_skill_list_opens_course(self):
        from .models import Course
        c = Course.objects.get(slug='python-programming')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        self.assertEqual(Skill.objects.get(user=self.u, name=c.title).course, c)
        self.assertContains(self.client.get(reverse('skills')), reverse('course_detail', args=[c.slug]))

    def test_name_match_links_without_explicit_course(self):
        from .models import Course
        c = Course.objects.get(slug='aws-cloud')
        Skill.objects.create(user=self.u, name='aws cloud fundamentals')
        self.assertContains(self.client.get(reverse('skills')), reverse('course_detail', args=[c.slug]))

    def test_unlinked_skill_has_no_course_link(self):
        Skill.objects.create(user=self.u, name='Origami')
        r = self.client.get(reverse('skills'))
        self.assertContains(r, 'No linked course')

    def test_linked_skill_progress_follows_course(self):
        from .models import Lab, Course
        c = Course.objects.get(slug='git-cicd')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        lab = Lab.objects.get(code='GIT-L01')
        for i in range(lab.step_count):
            self.client.post(reverse('lab_step', args=[lab.code, i]))
        s = Skill.objects.get(user=self.u, course=c)
        self.assertEqual(s.progress, c.progress_for(self.u))
        self.assertGreater(s.progress, 0)

    def test_form_titles(self):
        t = Task.objects.create(user=self.u, title='T', deadline=self.tomorrow)
        self.assertContains(self.client.get(reverse('task_edit', args=[t.pk])), 'Edit task')
        self.assertContains(self.client.get(reverse('task_add')), 'Add task')


class CourseMatchTests(Base):
    def test_prefix_match_is_unique_only(self):
        from .models import Course
        from .views import match_course
        courses = list(Course.objects.all())
        self.assertEqual(match_course('Python', courses).slug, 'python-programming')
        self.assertEqual(match_course('docker', courses).slug, 'docker-containers')
        self.assertIsNone(match_course('Network Based', courses))
        self.assertIsNone(match_course('Go', courses))


class CourseSkillSyncTests(Base):
    def test_finishing_course_and_unticking_module_syncs_skill_status(self):
        from .models import Course, Module, Lab, ModuleProgress
        c = Course.objects.get(slug='git-cicd')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        skill = Skill.objects.get(user=self.u, course=c)
        for module in c.modules.all():
            self.client.post(reverse('module_toggle', args=[module.pk]))
        for lab in c.labs.all():
            for idx in range(lab.step_count):
                self.client.post(reverse('lab_step', args=[lab.code, idx]))
        skill.refresh_from_db()
        self.assertEqual(c.progress_for(self.u), 100)
        self.assertEqual(skill.status, 'completed')
        first_module = c.modules.first()
        self.client.post(reverse('module_toggle', args=[first_module.pk]))
        skill.refresh_from_db()
        self.assertEqual(skill.status, 'in_progress')

    def test_dashboard_counts_completed_course_linked_skill(self):
        from .models import Course, Module
        c = Course.objects.get(slug='git-cicd')
        self.client.post(reverse('course_enroll', args=[c.slug]))
        for module in c.modules.all():
            self.client.post(reverse('module_toggle', args=[module.pk]))
        from .models import Lab
        for lab in c.labs.all():
            for idx in range(lab.step_count):
                self.client.post(reverse('lab_step', args=[lab.code, idx]))
        response = self.client.get(reverse('dashboard'))
        self.assertGreaterEqual(response.context['counts']['completed'], 1)

    def test_manual_completed_skill_is_not_demoted_on_read(self):
        from .models import Course
        course = Course.objects.get(slug='git-cicd')
        skill = Skill.objects.create(user=self.u, course=course, name='Manual completion', status='completed')
        self.client.get(reverse('skills'))
        self.client.get(reverse('dashboard'))
        skill.refresh_from_db()
        self.assertEqual(skill.status, 'completed')

    def test_course_options_include_category_and_module_redirect_anchor(self):
        from .models import Course, Module
        c = Course.objects.get(slug='docker-containers')
        response = self.client.get(reverse('skill_add'))
        self.assertContains(response, f'data-category="{c.skill_category}"')
        module = c.modules.first()
        result = self.client.post(reverse('module_toggle', args=[module.pk]), {'next': reverse('roadmap')})
        self.assertTrue(result.url.endswith(f'#mod-{module.pk}'))

    def test_completed_lab_step_check_css_exists(self):
        from pathlib import Path
        css_path = Path(__file__).resolve().parent / 'static' / 'tracker' / 'css' / 'style.css'
        self.assertIn('.steps li.done .check{background:var(--g-green)', css_path.read_text())



class DailyTaskLearningFlowTests(Base):
    def test_task_stays_open_until_explicit_completion_and_daily_history_is_saved(self):
        from .models import DailyTaskUpdate
        task = Task.objects.create(
            user=self.u, title='Learn AWS S3', deadline=self.tomorrow,
            point_of_view='I want to understand private object storage.',
        )
        response = self.client.post(reverse('task_daily_update', args=[task.pk]), {
            'update_date': timezone.localdate().isoformat(),
            'progress_percent': '20',
            'point_of_view': 'The console was new to me.',
            'what_learned': 'Buckets store objects and have access controls.',
            'practical_work': 'Created a test bucket.',
        })
        self.assertRedirects(response, reverse('task_detail', args=[task.pk]))
        task.refresh_from_db()
        self.assertFalse(task.completed)
        entry = DailyTaskUpdate.objects.get(task=task)
        self.assertEqual(entry.progress_percent, 20)
        self.assertEqual(entry.what_learned, 'Buckets store objects and have access controls.')
        self.assertContains(self.client.get(reverse('task_detail', args=[task.pk])), 'Created a test bucket.')

    def test_daily_entry_is_updated_not_duplicated_for_same_date(self):
        from .models import DailyTaskUpdate
        task = Task.objects.create(user=self.u, title='Study Git', deadline=self.tomorrow)
        payload = {
            'update_date': timezone.localdate().isoformat(),
            'progress_percent': '10', 'what_learned': 'First draft',
        }
        self.client.post(reverse('task_daily_update', args=[task.pk]), payload)
        payload.update(progress_percent='25', what_learned='Updated explanation')
        self.client.post(reverse('task_daily_update', args=[task.pk]), payload)
        self.assertEqual(DailyTaskUpdate.objects.filter(task=task).count(), 1)
        self.assertEqual(DailyTaskUpdate.objects.get(task=task).progress_percent, 25)

    def test_timer_session_can_be_linked_to_task(self):
        from .models import LearningSession
        task = Task.objects.create(user=self.u, title='Practise Python', deadline=self.tomorrow)
        response = self.client.post(reverse('learning_session_start'), {'task': task.pk})
        self.assertRedirects(response, reverse('task_detail', args=[task.pk]))
        session = LearningSession.objects.get(user=self.u, ended_at__isnull=True)
        self.assertEqual(session.task, task)
        self.assertEqual(session.topic, task.title)

    def test_cannot_save_future_daily_update(self):
        from .models import DailyTaskUpdate
        task = Task.objects.create(user=self.u, title='Study safely', deadline=self.tomorrow)
        future = timezone.localdate() + timedelta(days=1)
        self.client.post(reverse('task_daily_update', args=[task.pk]), {
            'update_date': future.isoformat(), 'progress_percent': 5, 'what_learned': 'Future note',
        })
        self.assertFalse(DailyTaskUpdate.objects.filter(task=task).exists())

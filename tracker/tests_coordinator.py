from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .analytics import learner_risk, overall_progress_map
from .models import (
    Activity, CoordinatorAssignment, Course, Enrollment, Goal, Lab, LabProgress,
    Module, ModuleProgress, Profile, Skill, Task, DailyTaskUpdate, CoordinatorQuestion,
)


User = get_user_model()


@override_settings(JOSTEL_COORDINATOR_SECRET='JOSTEL-COORD-2026')
class CoordinatorAccessTests(TestCase):
    def setUp(self):
        self.learner = User.objects.create_user('learner_a', email='private-learner@example.test', password='LearnerPass123!')
        self.coordinator = User.objects.create_user('coord_a', email='private-coord@example.test', password='CoordPass123!')
        self.other_coordinator = User.objects.create_user('coord_b', email='other-coord@example.test', password='CoordPass123!')
        Profile.objects.filter(user=self.coordinator).update(role=Profile.ROLE_COORDINATOR)
        Profile.objects.filter(user=self.other_coordinator).update(role=Profile.ROLE_COORDINATOR)

    def test_access_matrix(self):
        url = reverse('coordinator:overview')
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.login(username='learner_a', password='LearnerPass123!')
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        self.client.login(username='coord_a', password='CoordPass123!')
        self.assertEqual(self.client.get(url).status_code, 200)
        CoordinatorAssignment.objects.create(coordinator=self.coordinator, learner=self.learner)
        self.assertContains(self.client.get(url), 'learner_a')

    def test_coordinator_can_view_learner_without_manual_assignment(self):
        self.client.login(username='coord_a', password='CoordPass123!')
        url = reverse('coordinator:learner_detail', args=[self.learner.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertContains(self.client.get(reverse('coordinator:overview')), 'learner_a')

    def test_coordinator_cannot_view_another_coordinator_account_as_learner(self):
        self.client.login(username='coord_a', password='CoordPass123!')
        url = reverse('coordinator:learner_detail', args=[self.other_coordinator.pk])
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_coordinator_can_send_question_without_assignment(self):
        from .models import CoordinatorQuestion
        self.client.login(username='coord_a', password='CoordPass123!')
        url = reverse('coordinator:ask_question', args=[self.learner.pk])
        response = self.client.post(url, {'question': 'What did you practise today?'})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(CoordinatorQuestion.objects.filter(
            coordinator=self.coordinator, learner=self.learner,
            question='What did you practise today?'
        ).exists())


    def test_coordinator_can_review_daily_task_entry_and_ask_about_that_day(self):
        task = Task.objects.create(
            user=self.learner, title='Learn cloud storage',
            deadline=timezone.localdate() + timedelta(days=2),
            point_of_view='I want to understand object storage.',
        )
        entry = DailyTaskUpdate.objects.create(
            task=task, user=self.learner, update_date=timezone.localdate(),
            progress_percent=35, what_learned='Buckets store objects.',
            practical_work='Created a private bucket.',
        )
        self.client.login(username='coord_a', password='CoordPass123!')
        detail = self.client.get(reverse('coordinator:learner_detail', args=[self.learner.pk]))
        self.assertContains(detail, 'Learn cloud storage')
        self.assertContains(detail, 'Created a private bucket.')
        response = self.client.post(reverse('coordinator:ask_question', args=[self.learner.pk]), {
            'daily_update': entry.pk, 'question': 'Why did you enable private access?',
        })
        self.assertEqual(response.status_code, 302)
        question = CoordinatorQuestion.objects.get(learner=self.learner)
        self.assertEqual(question.daily_update, entry)
        self.client.logout()
        self.client.login(username='learner_a', password='LearnerPass123!')
        task_page = self.client.get(reverse('task_detail', args=[task.pk]))
        self.assertContains(task_page, 'Why did you enable private access?')

    def test_coordinator_can_delete_another_regular_account(self):
        self.client.login(username='coord_a', password='CoordPass123!')
        response = self.client.post(reverse('coordinator:delete_account', args=[self.learner.pk]))
        self.assertRedirects(response, reverse('coordinator:overview'), fetch_redirect_response=False)
        self.assertFalse(User.objects.filter(pk=self.learner.pk).exists())

    def test_coordinator_cannot_delete_their_own_account(self):
        self.client.login(username='coord_a', password='CoordPass123!')
        response = self.client.post(reverse('coordinator:delete_account', args=[self.coordinator.pk]))
        self.assertRedirects(response, reverse('coordinator:overview'), fetch_redirect_response=False)
        self.assertTrue(User.objects.filter(pk=self.coordinator.pk).exists())

    def test_coordinator_write_requests_are_rejected(self):
        CoordinatorAssignment.objects.create(coordinator=self.coordinator, learner=self.learner)
        self.client.login(username='coord_a', password='CoordPass123!')
        before = Skill.objects.filter(user=self.learner).count()
        response = self.client.post(reverse('coordinator:overview'), {'name': 'Injected'})
        self.assertEqual(response.status_code, 405)
        self.assertEqual(Skill.objects.filter(user=self.learner).count(), before)

    def test_assignment_rejects_wrong_roles_and_self_assignment(self):
        with self.assertRaises(Exception):
            CoordinatorAssignment.objects.create(coordinator=self.learner, learner=self.coordinator)
        with self.assertRaises(Exception):
            CoordinatorAssignment.objects.create(coordinator=self.coordinator, learner=self.coordinator)

    def test_detail_rejects_write_methods(self):
        CoordinatorAssignment.objects.create(coordinator=self.coordinator, learner=self.learner)
        self.client.login(username='coord_a', password='CoordPass123!')
        url = reverse('coordinator:learner_detail', args=[self.learner.pk])
        self.assertEqual(self.client.post(url, {'role': 'coordinator'}).status_code, 405)

    def test_shared_login_rejects_learner_when_coordinator_selected(self):
        response = self.client.post(reverse('login'), {
            'account_type': 'coordinator',
            'username': 'learner_a', 'password': 'LearnerPass123!',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Username or password is incorrect.')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_shared_login_redirects_selected_coordinator(self):
        response = self.client.post(reverse('login'), {
            'account_type': 'coordinator',
            'username': 'coord_a', 'password': 'CoordPass123!',
            'coordinator_access_code': 'JOSTEL-COORD-2026',
        })
        self.assertRedirects(response, '/coordinator/', fetch_redirect_response=False)

    def test_private_email_and_lab_notes_are_not_rendered(self):
        course = Course.objects.create(
            slug='privacy-course', title='Privacy Course', category='Testing',
            summary='A course for privacy testing',
        )
        lab = Lab.objects.create(
            course=course, code='PRIV-L01', title='Private lab', tag='Testing',
            problem='Problem', environment='Environment', prerequisites='None',
            steps='First step\nSecond step', commands='echo test', expected='Done',
            validation='Check output', errors='None', troubleshooting='None',
        )
        Enrollment.objects.create(user=self.learner, course=course)
        LabProgress.objects.create(user=self.learner, lab=lab, done='0', notes='SECRET_PRIVATE_LAB_NOTE')
        CoordinatorAssignment.objects.create(coordinator=self.coordinator, learner=self.learner)
        self.client.login(username='coord_a', password='CoordPass123!')
        response = self.client.get(reverse('coordinator:learner_detail', args=[self.learner.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'SECRET_PRIVATE_LAB_NOTE')
        self.assertNotContains(response, 'private-learner@example.test')


class CoordinatorMetricTests(TestCase):
    def test_risk_rules(self):
        now = timezone.now()
        self.assertTrue(learner_risk(None, 0, now))
        self.assertTrue(learner_risk(now - timedelta(days=8), 0, now))
        self.assertTrue(learner_risk(now, 3, now))
        self.assertFalse(learner_risk(now, 2, now))

    def test_overall_progress_is_average_of_skill_progress(self):
        user = User.objects.create_user('metric_learner', password='MetricPass123!')
        Skill.objects.create(user=user, name='Completed skill', status='completed')
        Skill.objects.create(user=user, name='Empty skill', status='not_started')
        self.assertEqual(overall_progress_map([user])[user.pk], 50)

    def test_course_progress_uses_module_and_lab_completions(self):
        user = User.objects.create_user('course_learner', password='CoursePass123!')
        course = Course.objects.create(slug='metric-course', title='Metric Course', category='Testing', summary='Summary')
        module = Module.objects.create(course=course, order=1, title='Module one')
        ModuleProgress.objects.create(user=user, module=module)
        Enrollment.objects.create(user=user, course=course)
        skill = Skill.objects.create(user=user, name='Metric Course', course=course)
        self.assertEqual(skill.progress, 100)

    def test_new_users_receive_learner_profile(self):
        user = User.objects.create_user('new_learner', password='NewPass123!')
        self.assertEqual(user.profile.role, Profile.ROLE_LEARNER)


@override_settings(JOSTEL_COORDINATOR_SECRET='JOSTEL-COORD-2026')
class RegistrationRoleTests(TestCase):
    def test_registration_defaults_to_learner(self):
        response = self.client.post(reverse('register'), {
            'username': 'newlearner', 'email': 'newlearner@example.test',
            'password1': 'StrongPass123!x', 'password2': 'StrongPass123!x',
            'account_type': 'learner',
        })
        self.assertRedirects(response, reverse('dashboard'), fetch_redirect_response=False)
        user = User.objects.get(username='newlearner')
        self.assertEqual(user.profile.role, Profile.ROLE_LEARNER)

    def test_coordinator_registration_requires_access_code(self):
        from django.test import override_settings
        payload = {
            'username': 'newcoord', 'email': 'newcoord@example.test',
            'password1': 'StrongPass123!x', 'password2': 'StrongPass123!x',
            'account_type': 'coordinator', 'coordinator_access_code': 'wrong-code',
        }
        with override_settings(JOSTEL_COORDINATOR_SECRET='JOSTEL-COORD-2026'):
            response = self.client.post(reverse('register'), payload)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='newcoord').exists())

    def test_coordinator_registration_with_valid_code(self):
        from django.test import override_settings
        payload = {
            'username': 'newcoord', 'email': 'newcoord@example.test',
            'password1': 'StrongPass123!x', 'password2': 'StrongPass123!x',
            'account_type': 'coordinator', 'coordinator_access_code': 'JOSTEL-COORD-2026',
        }
        with override_settings(JOSTEL_COORDINATOR_SECRET='JOSTEL-COORD-2026'):
            response = self.client.post(reverse('register'), payload)
        self.assertRedirects(response, '/coordinator/', fetch_redirect_response=False)
        user = User.objects.get(username='newcoord')
        self.assertEqual(user.profile.role, Profile.ROLE_COORDINATOR)
        self.client.logout()
        login_response = self.client.post(reverse('login'), {
            'account_type': 'coordinator', 'username': 'newcoord',
            'password': 'StrongPass123!x',
            'coordinator_access_code': 'JOSTEL-COORD-2026',
        })
        self.assertRedirects(login_response, '/coordinator/', fetch_redirect_response=False)

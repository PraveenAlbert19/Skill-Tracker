from django.contrib.auth import views as auth
from django.urls import path

from . import views as v

urlpatterns = [
    path('login/', auth.LoginView.as_view(), name='login'),
    path('logout/', auth.LogoutView.as_view(), name='logout'),
    path('register/', v.register, name='register'),
    path('', v.dashboard, name='dashboard'),
    path('progress/', v.progress, name='progress'),
    path('skills/', v.SkillList.as_view(), name='skills'),
    path('skills/new/', v.SkillCreate.as_view(), name='skill_add'),
    path('skills/<int:pk>/edit/', v.SkillUpdate.as_view(), name='skill_edit'),
    path('skills/<int:pk>/delete/', v.SkillDelete.as_view(), name='skill_delete'),
    path('goals/', v.GoalList.as_view(), name='goals'),
    path('goals/new/', v.GoalCreate.as_view(), name='goal_add'),
    path('goals/<int:pk>/edit/', v.GoalUpdate.as_view(), name='goal_edit'),
    path('goals/<int:pk>/delete/', v.GoalDelete.as_view(), name='goal_delete'),
    path('goals/<int:pk>/progress/', v.goal_progress, name='goal_progress'),
    path('tasks/', v.TaskList.as_view(), name='tasks'),
    path('tasks/new/', v.TaskCreate.as_view(), name='task_add'),
    path('tasks/<int:pk>/edit/', v.TaskUpdate.as_view(), name='task_edit'),
    path('tasks/<int:pk>/delete/', v.TaskDelete.as_view(), name='task_delete'),
    path('tasks/<int:pk>/toggle/', v.task_toggle, name='task_toggle'),
    path('courses/', v.course_list, name='courses'),
    path('courses/<slug:slug>/', v.course_detail, name='course_detail'),
    path('courses/<slug:slug>/enroll/', v.course_enroll, name='course_enroll'),
    path('courses/<slug:slug>/pdf/', v.course_pdf, name='course_pdf'),
    path('roadmap/', v.roadmap, name='roadmap'),
    path('modules/<int:pk>/toggle/', v.module_toggle, name='module_toggle'),
    path('labs/', v.lab_list, name='labs'),
    path('labs/<str:code>/', v.lab_detail, name='lab_detail'),
    path('labs/<str:code>/step/<int:idx>/', v.lab_step, name='lab_step'),
    path('labs/<str:code>/notes/', v.lab_notes, name='lab_notes'),
    path('labs/<str:code>/reset/', v.lab_reset, name='lab_reset'),
    path('labs/<str:code>/pdf/', v.lab_pdf, name='lab_pdf'),
]

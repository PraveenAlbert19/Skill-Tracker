from django.urls import path

from . import coordinator_views as v

app_name = 'coordinator'
urlpatterns = [
    path('login/', v.coordinator_login, name='login'),
    path('', v.learner_list, name='overview'),
    path('accounts/', v.account_management, name='accounts'),
    path('questions/', v.questions_dashboard, name='questions'),
    path('learners/<int:learner_id>/', v.learner_detail, name='learner_detail'),
    path('learners/<int:learner_id>/delete/', v.delete_learner, name='delete_learner'),
    path('accounts/<int:account_id>/delete/', v.delete_account, name='delete_account'),
    path('learners/<int:learner_id>/ask/', v.ask_learner_question, name='ask_question'),
]

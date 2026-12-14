from django.urls import path
from .views import UserDetailView, HealthCheckView

urlpatterns = [
    path('user/me/', UserDetailView.as_view(), name='user-detail'),
    path('health/', HealthCheckView.as_view(), name='health-check'),
]
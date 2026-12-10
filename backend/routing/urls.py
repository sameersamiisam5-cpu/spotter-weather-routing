from django.urls import path
from .views import health_check, plan_route

urlpatterns = [
    path("health", health_check, name="health-check"),
    path("plan-route", plan_route, name="plan-route"),
]

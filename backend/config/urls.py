from django.contrib import admin
from django.urls import path
from planner.views import health, plan_route

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", health),
    path("api/plan/", plan_route),
]

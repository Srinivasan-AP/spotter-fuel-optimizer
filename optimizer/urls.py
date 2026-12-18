from django.urls import path

from .views import HealthView, RouteOptimizeView

urlpatterns = [
    path("route/optimize/", RouteOptimizeView.as_view(), name="route-optimize"),
    path("health/", HealthView.as_view(), name="health"),
]

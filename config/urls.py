from django.urls import path
from optimizer.views import optimize_route
urlpatterns = [path("api/v1/route/optimize/", optimize_route, name="optimize-route")]

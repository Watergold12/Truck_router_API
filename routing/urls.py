from django.urls import path
from routing.views import RouteAPIView, RouteMapView

urlpatterns = [path("route/map/", RouteMapView.as_view(), name="route-map"), path("route/", RouteAPIView.as_view(), name="route")]

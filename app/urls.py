# app/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("oauth/redirect/", views.oauth_redirect, name="oauth_redirect"),
    path("oauth/callback/", views.oauth_callback, name="oauth_callback"),
    path("customers/", views.list_customers, name="list_customers"),
    path("customers/<int:customer_id>/", views.get_customer, name="get_customer"),
    path("orders/", views.list_orders, name="list_orders"),
    path("orders/<int:order_id>/", views.get_order, name="get_order"),
    path("orders/statuses/", views.get_order_statuses, name="get_order_statuses"),
    path("orders/<int:order_id>/update-status/", views.update_order_status, name="update_order_status"),
    path("logout/", views.logout_view, name="logout"),
    path("console/", views.api_console, name="api_console"),
]

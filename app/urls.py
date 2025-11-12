# app/urls.py
from django.urls import path
from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("oauth/redirect/", views.oauth_redirect, name="oauth_redirect"),
    path("oauth/callback/", views.oauth_callback, name="oauth_callback"),
    path("customers/", views.list_customers, name="list_customers"),
    path("customers/<int:customer_id>/", views.get_customer, name="get_customer"),
]

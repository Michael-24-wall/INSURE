from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    AdminInsurerPaymentSettingViewSet,
    CardCallbackView,
    CommissionViewSet,
    DirectPaymentInitiateView,
    DirectPaymentMethodsView,
    InsurerPaymentSettingViewSet,
    MpesaCallbackView,
    PaymentViewSet,
    RefundViewSet,
    TransactionViewSet,
)

router = DefaultRouter()
router.register("transactions", TransactionViewSet, basename="transactions")
router.register("refunds", RefundViewSet, basename="refunds")
router.register("commissions", CommissionViewSet, basename="commissions")
router.register("", PaymentViewSet, basename="payments")

urlpatterns = [
    path("mpesa/callback/", MpesaCallbackView.as_view(), name="mpesa-callback"),
    path("stk-callback/", MpesaCallbackView.as_view(), name="stk-callback"),
    path("card/callback/", CardCallbackView.as_view(), name="card-callback"),
    path(
        "insurer-settings/",
        InsurerPaymentSettingViewSet.as_view({"get": "list", "post": "create"}),
        name="insurer-payment-setting-list",
    ),
    path(
        "insurer-settings/<uuid:pk>/",
        InsurerPaymentSettingViewSet.as_view(
            {"get": "retrieve", "patch": "partial_update", "delete": "destroy"}
        ),
        name="insurer-payment-setting-detail",
    ),
    path(
        "admin/insurer-settings/",
        AdminInsurerPaymentSettingViewSet.as_view({"get": "list"}),
        name="admin-insurer-payment-setting-list",
    ),
    path(
        "admin/insurer-settings/<uuid:pk>/verify/",
        AdminInsurerPaymentSettingViewSet.as_view({"post": "verify"}),
        name="admin-insurer-payment-setting-verify",
    ),
    path(
        "admin/insurer-settings/<uuid:pk>/suspend/",
        AdminInsurerPaymentSettingViewSet.as_view({"post": "suspend"}),
        name="admin-insurer-payment-setting-suspend",
    ),
    path(
        "admin/insurer-settings/<uuid:pk>/activate/",
        AdminInsurerPaymentSettingViewSet.as_view({"post": "activate"}),
        name="admin-insurer-payment-setting-activate",
    ),
    path(
        "admin/insurer-settings/<uuid:pk>/",
        AdminInsurerPaymentSettingViewSet.as_view({"get": "retrieve"}),
        name="admin-insurer-payment-setting-detail",
    ),
    path("direct/methods/", DirectPaymentMethodsView.as_view(), name="direct-payment-methods"),
    path("direct/initiate/", DirectPaymentInitiateView.as_view(), name="direct-payment-initiate"),
    path("", include(router.urls)),
]

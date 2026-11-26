from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.integrations.views import KraPinByIdLookupView, KraPinVerifyView, KraTestAuthView


def health(_request):
    return JsonResponse({"status": "ok", "service": "autoinssure-connect"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health, name="health"),
    path("api/integrations/kra/test-auth/", KraTestAuthView.as_view(), name="kra-test-auth-root"),
    path("api/integrations/kra/verify-pin/", KraPinVerifyView.as_view(), name="kra-verify-pin-root"),
    path("api/integrations/kra/lookup-pin-by-id/", KraPinByIdLookupView.as_view(), name="kra-lookup-pin-by-id-root"),
    path("api/v1/", include("apps.common.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/organizations/", include("apps.organizations.urls")),
    path("api/v1/broker-network/", include("apps.broker_network.urls")),
    path("api/v1/broker-content/", include("apps.broker_content.urls")),
    path("api/v1/admin/broker-content/", include("apps.broker_content.admin_urls")),
    path("api/v1/public/broker-content/", include("apps.broker_content.public_urls")),
    path("api/v1/customer-attribution/", include("apps.customer_attribution.urls")),
    path("api/v1/insurer-crm/", include("apps.insurer_crm.urls")),
    path("api/v1/business-network/", include("apps.business_network.urls")),
    path("api/v1/vehicles/", include("apps.vehicles.urls")),
    path("api/v1/applications/", include("apps.application_workflows.urls")),
    path("api/v1/multiline-policies/", include("apps.policy_issuance.urls")),
    path("api/v1/", include("apps.insurance.urls")),
    path("api/v1/catalog/", include("apps.product_catalog.urls")),
    path("api/v1/dynamic-quotation/", include("apps.dynamic_quotation.urls")),
    path("api/v1/underwriting/", include("apps.underwriting.urls")),
    path("api/v1/inspections/", include("apps.inspections.urls")),
    path("api/v1/claims/", include("apps.claims.urls")),
    path("api/v1/payments/", include("apps.payments.urls")),
    path("api/v1/finance/", include("apps.finance.urls")),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/integrations/", include("apps.integrations.urls")),
    path("api/v1/ai/", include("apps.ai_services.urls")),
    path("api/v1/admin/", include("apps.analytics.urls")),
    path("api/v1/analytics/", include("apps.analytics.analytics_urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

if settings.PROMETHEUS_METRICS_ENABLED:
    urlpatterns += [path("", include("django_prometheus.urls"))]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

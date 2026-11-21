METRIC_DEFINITIONS = {
    "customers_total": {
        "label": "Total customers",
        "source": "accounts.User",
        "calculation": "Count of distinct users with role=customer visible through the selected insurer's quotation, application or policy records.",
    },
    "new_customers": {
        "label": "New customers",
        "source": "accounts.User.date_joined",
        "calculation": "Customers first created inside the selected date range; direct or broker attributed using customer_attribution.CustomerAttribution.",
    },
    "quotations_total": {
        "label": "Total quotations",
        "source": "insurance.QuotationRequest, insurance.Quotation",
        "calculation": "Distinct quotation requests, with issued quotation count reported separately.",
    },
    "applications_total": {
        "label": "Total applications",
        "source": "insurance.Application",
        "calculation": "Applications created in the selected range, scoped through quotation.insurer.",
    },
    "applications_pending": {
        "label": "Pending applications",
        "source": "insurance.Application.status",
        "calculation": "Current-state count where status is submitted, under_review, more_info or approved.",
    },
    "applications_approved": {
        "label": "Approved applications",
        "source": "insurance.Application.status, insurer_crm.ApplicationStatusHistory",
        "calculation": "Current-state approved count plus transition count from CRM status history when available.",
    },
    "applications_rejected": {
        "label": "Rejected applications",
        "source": "insurance.Application.status, insurer_crm.ApplicationStatusHistory",
        "calculation": "Current-state rejected count plus transition count from CRM status history when available.",
    },
    "policies_issued": {
        "label": "Policies issued",
        "source": "insurance.Policy.issued_at",
        "calculation": "Policies issued in the selected range; policy issuance is not inferred from payment collection.",
    },
    "active_policies": {
        "label": "Active policies",
        "source": "insurance.Policy.status, start_date, end_date",
        "calculation": "Current-state snapshot of policies with status=active and today inside the policy date window.",
    },
    "expiring_policies": {
        "label": "Expiring policies",
        "source": "insurance.Policy.end_date",
        "calculation": "Active policies expiring in the next 30 days; omitted where expiry data is unavailable.",
    },
    "customer_acquisition_trend": {
        "label": "Customer acquisition trend",
        "source": "accounts.User.date_joined, customer_attribution.CustomerAttribution",
        "calculation": "Monthly new customers split into direct and broker-referred by active attribution for the insurer.",
    },
    "unassigned_applications": {
        "label": "Unassigned applications",
        "source": "insurer_crm.ApplicationAssignment",
        "calculation": "Open applications without an active CRM assignment.",
    },
    "awaiting_underwriting": {
        "label": "Awaiting underwriting",
        "source": "insurance.Application.status",
        "calculation": "Applications currently in submitted or under_review.",
    },
    "awaiting_customer_information": {
        "label": "Awaiting customer information",
        "source": "insurance.Application.status",
        "calculation": "Applications currently in more_info plus CRM document requests in requested state.",
    },
    "awaiting_payment": {
        "label": "Awaiting payment",
        "source": "insurance.Application.status, payments.Payment",
        "calculation": "Approved applications with no succeeded or settled premium payment.",
    },
    "average_processing_days": {
        "label": "Average application processing time",
        "source": "insurer_crm.ApplicationStatusHistory, insurance.Application.submitted_at",
        "calculation": "Mean days from submission to the first terminal status in approved, rejected or policy_issued; applications without a terminal transition are excluded.",
    },
    "outstanding_tasks": {
        "label": "Outstanding operational tasks",
        "source": "insurance.Application, insurer_crm.ApplicationAssignment, insurer_crm.ApplicationDocumentRequest",
        "calculation": "Unassigned open applications, applications awaiting information, approved applications awaiting payment and submitted CRM document requests.",
    },
    "department_workload": {
        "label": "Department workload",
        "source": "organizations.Membership.department, insurer_crm.ApplicationAssignment",
        "calculation": "Active assignments grouped by assignee department; employees without a department are listed as Unassigned department.",
    },
    "employee_productivity": {
        "label": "Employee productivity",
        "source": "insurer_crm.ApplicationAssignment, insurer_crm.ApplicationStatusHistory",
        "calculation": "Transparent activity counts: applications assigned, statuses actioned, terminal outcomes and median-style average handling time; volume is not a performance score.",
    },
    "direct_acquisitions": {
        "label": "Direct customer acquisitions",
        "source": "customer_attribution.WorkflowAttribution.source",
        "calculation": "Quotation requests or applications with source=direct or no broker attribution.",
    },
    "broker_referred_acquisitions": {
        "label": "Broker-referred acquisitions",
        "source": "customer_attribution.WorkflowAttribution",
        "calculation": "Workflows with a broker attribution record; a referral is never counted as a sale.",
    },
    "applications_by_broker": {
        "label": "Applications by broker",
        "source": "customer_attribution.WorkflowAttribution.broker",
        "calculation": "Applications grouped by attributed broker and insurer.",
    },
    "applications_by_category": {
        "label": "Applications by insurance category",
        "source": "insurance.Product.category, insurance.Quotation.product",
        "calculation": "Applications grouped by the selected product category; uncategorised workflows are separated.",
    },
    "product_performance": {
        "label": "Product performance",
        "source": "insurance.Product, analytics.MarketplaceEvent, insurance.Quotation, insurance.Application, insurance.Policy",
        "calculation": "Privacy-safe event counts from MarketplaceEvent joined to real quote, application and policy records by product.",
    },
    "acquisition_channels": {
        "label": "Customer acquisition channels",
        "source": "customer_attribution.WorkflowAttribution, insurance.QuotationRequest",
        "calculation": "Direct, broker referral, open marketplace and directed insurer channels based on recorded workflow fields.",
    },
    "employee_assigned": {
        "label": "Applications assigned",
        "source": "insurer_crm.ApplicationAssignment",
        "calculation": "Assignments created in the selected range, grouped by assignee.",
    },
    "employee_processed": {
        "label": "Applications processed",
        "source": "insurer_crm.ApplicationStatusHistory.actor",
        "calculation": "Distinct applications with at least one status transition actioned by the employee in the selected range.",
    },
    "employee_approved_rejected": {
        "label": "Applications approved or rejected",
        "source": "insurer_crm.ApplicationStatusHistory",
        "calculation": "Terminal transitions to approved or rejected attributed to the employee.",
    },
    "employee_outstanding": {
        "label": "Outstanding workload",
        "source": "insurer_crm.ApplicationAssignment, insurance.Application",
        "calculation": "Active assignments on applications not yet in a terminal state.",
    },
    "employee_average_handling_days": {
        "label": "Average handling time",
        "source": "insurer_crm.ApplicationAssignment, insurer_crm.ApplicationStatusHistory",
        "calculation": "Mean days from assignment to first terminal transition by that employee; missing terminal history is excluded.",
    },
    "employee_overdue_tasks": {
        "label": "Overdue tasks",
        "source": "insurer_crm.ApplicationDocumentRequest.due_at",
        "calculation": "CRM document requests with a due date in the past and status requested or submitted.",
    },
    "broker_referrals": {
        "label": "Total referrals",
        "source": "customer_attribution.CustomerReferral",
        "calculation": "Customer referral records created in the range; referral is distinct from registration and sale.",
    },
    "broker_registered_customers": {
        "label": "Successful customer registrations",
        "source": "customer_attribution.CustomerReferral.customer",
        "calculation": "Distinct customers attached to active referrals for the broker and insurer.",
    },
    "broker_quotations": {
        "label": "Quotations generated",
        "source": "customer_attribution.WorkflowAttribution, insurance.QuotationRequest, insurance.Quotation",
        "calculation": "Quotation requests and issued quotations linked to broker-attributed workflows.",
    },
    "broker_applications": {
        "label": "Applications submitted",
        "source": "customer_attribution.WorkflowAttribution.application",
        "calculation": "Applications linked to broker-attributed workflows.",
    },
    "broker_policies_issued": {
        "label": "Policies issued",
        "source": "insurance.Policy, customer_attribution.WorkflowAttribution",
        "calculation": "Policies whose application carries broker attribution; no policy is counted from referral alone.",
    },
    "broker_conversion_rate": {
        "label": "Referral conversion rate",
        "source": "customer_attribution.CustomerReferral, insurance.Policy",
        "calculation": "Policies divided by referrals for the same broker and period, expressed as a percentage; zero referrals returns zero.",
    },
    "broker_processing_progress": {
        "label": "Application processing progress",
        "source": "insurance.Application.status",
        "calculation": "Broker-attributed applications grouped by their current application status.",
    },
    "broker_performance_by_insurer": {
        "label": "Performance by insurer",
        "source": "customer_attribution.CustomerReferral.insurer, insurance.Policy",
        "calculation": "Referral, application and policy counts grouped by insurer; insurers see only their own insurer row.",
    },
    "broker_performance_by_category": {
        "label": "Performance by insurance category",
        "source": "insurance.Product.category, customer_attribution.WorkflowAttribution",
        "calculation": "Broker-attributed applications and policies grouped by product category.",
    },
    "product_views": {
        "label": "Product views",
        "source": "analytics.MarketplaceEvent.event_type=product_view",
        "calculation": "Daily deduplicated privacy-safe product view events; not raw pageviews.",
    },
    "deal_impressions": {
        "label": "Deal impressions",
        "source": "analytics.MarketplaceEvent.event_type=deal_view",
        "calculation": "Daily deduplicated privacy-safe deal view events; not advertising impressions.",
    },
    "customer_enquiries": {
        "label": "Customer enquiries",
        "source": "insurance.CategoryInterest, analytics.MarketplaceEvent.event_type=enquiry",
        "calculation": "Category interest records and recorded enquiry events; product-level enquiries are reported only where a product is attached.",
    },
    "product_quote_requests": {
        "label": "Quotation requests",
        "source": "insurance.QuotationRequest.product, analytics.MarketplaceEvent.event_type=quote_request",
        "calculation": "Quotation requests for the product, supplemented by recorded quote_request events.",
    },
    "product_applications": {
        "label": "Applications",
        "source": "insurance.Application.quotation.product",
        "calculation": "Applications whose selected quotation references the product.",
    },
    "product_policies_issued": {
        "label": "Policies issued",
        "source": "insurance.Policy.product",
        "calculation": "Policies issued for the product in the selected range.",
    },
    "product_conversion_rate": {
        "label": "Product conversion rate",
        "source": "insurance.Policy, insurance.QuotationRequest",
        "calculation": "Policies divided by quotation requests for the product, expressed as a percentage.",
    },
    "product_engagement_trend": {
        "label": "Product engagement trend",
        "source": "analytics.MarketplaceEvent.created_at",
        "calculation": "Monthly counts of real product, deal, enquiry and quote events by event type.",
    },
    "product_performance_by_category": {
        "label": "Performance by insurance category",
        "source": "insurance.Product.category",
        "calculation": "Product records and linked real workflow metrics grouped by category.",
    },
    "claims_total": {
        "label": "Total claims",
        "source": "claims.Claim",
        "calculation": "Claims created in the selected range, scoped through claim.policy.insurer.",
    },
    "claims_new": {
        "label": "New claims",
        "source": "claims.Claim.status=submitted",
        "calculation": "Claims currently in submitted status.",
    },
    "claims_under_review": {
        "label": "Claims under review",
        "source": "claims.Claim.status",
        "calculation": "Claims in under_review, inspection_scheduled or assessment.",
    },
    "claims_awaiting_documents": {
        "label": "Claims awaiting documents",
        "source": "claims.Claim.status=info_required",
        "calculation": "Claims currently requiring additional information.",
    },
    "claims_assigned": {
        "label": "Claims assigned to employees",
        "source": "claims.Claim.officer",
        "calculation": "Claims with a currently assigned officer; historical assignment is not available.",
    },
    "claims_approved": {
        "label": "Approved claims",
        "source": "claims.Claim.status=approved",
        "calculation": "Claims currently approved. Approval is distinct from settlement.",
    },
    "claims_rejected": {
        "label": "Rejected claims",
        "source": "claims.Claim.status=rejected",
        "calculation": "Claims currently rejected.",
    },
    "claims_closed": {
        "label": "Closed claims",
        "source": "claims.Claim.status=closed",
        "calculation": "Claims currently closed.",
    },
    "claims_settled": {
        "label": "Settled claims",
        "source": "claims.Claim.settled_at, claims.Claim.settled_amount",
        "calculation": "Claims explicitly transitioned to settled; reported separately from approval and finance settlement records.",
    },
    "claims_average_processing_days": {
        "label": "Average claims processing duration",
        "source": "claims.Claim.created_at, claims.ClaimStatusHistory",
        "calculation": "Mean days from claim creation to the first recorded terminal status; claims without terminal history are excluded.",
    },
    "claims_by_category": {
        "label": "Claims by insurance category",
        "source": "claims.Claim.policy.product.category",
        "calculation": "Claims grouped by policy product category; uncategorised claims are separated.",
    },
    "claims_workload": {
        "label": "Claims workload by employee",
        "source": "claims.Claim.officer",
        "calculation": "Open and total claims grouped by assigned officer.",
    },
    "payments_received": {
        "label": "Payments received",
        "source": "payments.Payment.created_at",
        "calculation": "Payment records created in the selected range with succeeded or settled status; collection is not revenue recognition.",
    },
    "payments_verified": {
        "label": "Verified payments",
        "source": "payments.Payment.verified_at",
        "calculation": "Payments with a verification timestamp and succeeded or settled status, filtered by verification date.",
    },
    "payments_pending": {
        "label": "Pending payments",
        "source": "payments.Payment.status",
        "calculation": "Payments currently pending or processing.",
    },
    "payments_failed": {
        "label": "Failed payments",
        "source": "payments.Payment.status=failed",
        "calculation": "Payments currently failed.",
    },
    "refunds": {
        "label": "Refunds",
        "source": "payments.Refund.status=completed",
        "calculation": "Completed refund amount and count by completion date.",
    },
    "premiums_collected": {
        "label": "Premiums collected",
        "source": "payments.Payment.purpose=premium",
        "calculation": "Succeeded or settled premium payments with verification timestamp. Label intentionally avoids accounting revenue treatment.",
    },
    "commissions": {
        "label": "Existing commission records",
        "source": "payments.Commission",
        "calculation": "Recorded commission amounts by status; no new accrual or payout is created.",
    },
    "ledger_balances": {
        "label": "Existing ledger balances",
        "source": "finance.JournalEntry, finance.LedgerEntry",
        "calculation": "Posted, non-reversed ledger entries grouped by account; snapshot metric not date-filtered.",
    },
    "payment_activity_by_insurer": {
        "label": "Payment activity by insurer",
        "source": "payments.Payment.application.quotation.insurer, payments.Payment.policy.insurer",
        "calculation": "Payment counts and amounts grouped by the insurer resolved from application or policy.",
    },
    "payment_activity_by_category": {
        "label": "Payment activity by insurance category",
        "source": "payments.Payment.application/policy -> product.category",
        "calculation": "Payment counts and amounts grouped by product category.",
    },
    "payment_method_breakdown": {
        "label": "Payment method breakdown",
        "source": "payments.Payment.method",
        "calculation": "Payment count and collected amount grouped by payment method.",
    },
    "registered_insurers": {
        "label": "Registered insurers",
        "source": "insurance.Insurer, organizations.Organization",
        "calculation": "Insurer records grouped by linked organization status.",
    },
    "verified_insurers": {
        "label": "Verified insurers",
        "source": "organizations.Organization.status=verified",
        "calculation": "Insurer organizations currently verified.",
    },
    "pending_insurer_applications": {
        "label": "Pending insurer applications",
        "source": "insurance.InsurerApplication.status",
        "calculation": "Insurer onboarding applications in submitted, under_review, information_required or resubmitted.",
    },
    "active_brokers": {
        "label": "Active brokers",
        "source": "broker_network.BrokerProfile.status=verified, InsurerBrokerAppointment.status=active",
        "calculation": "Verified brokers and active insurer appointments; operating rights require can_operate and appointment referral eligibility.",
    },
    "pending_broker_applications": {
        "label": "Pending broker applications",
        "source": "broker_network.BrokerApplication.status",
        "calculation": "Broker applications in submitted or more_info.",
    },
    "published_products": {
        "label": "Published products",
        "source": "insurance.Product.status=published",
        "calculation": "Non-deleted products currently published.",
    },
    "published_deals": {
        "label": "Published deals",
        "source": "insurance.ProductDeal",
        "calculation": "Deals in published status inside their effective date window.",
    },
    "organization_verification_backlog": {
        "label": "Organization verification backlog",
        "source": "organizations.Organization.status",
        "calculation": "Organizations in pending or more_info status.",
    },
    "broker_appointment_activity": {
        "label": "Broker appointment activity",
        "source": "broker_network.InsurerBrokerAppointment, InsurerBrokerAppointmentHistory",
        "calculation": "Appointment statuses and recorded status transitions in the selected range.",
    },
    "product_moderation_backlog": {
        "label": "Product moderation backlog",
        "source": "insurance.Product.status, insurance.ProductDeal.status",
        "calculation": "Products and deals in submitted or under_review status.",
    },
    "pending_document_reviews": {
        "label": "Pending document reviews",
        "source": "broker_network.BrokerDocument, insurer_crm.ApplicationDocumentRequest, insurance.InsurerDocument",
        "calculation": "Broker documents awaiting review, CRM customer document requests submitted for review and insurer documents pending verification.",
    },
    "platform_activity_trend": {
        "label": "Platform activity trend",
        "source": "analytics.MarketplaceEvent.created_at, audit.AuditLog.created_at",
        "calculation": "Monthly counts of recorded marketplace events and audit log records; absence of events means no data, never zero activity fabrication.",
    },
    "failed_integration_events": {
        "label": "Failed integration events",
        "source": "integrations.IntegrationLog.success=False, integrations.WebhookEvent.processed=False",
        "calculation": "Failed integration attempts and unprocessed webhook events in the selected range.",
    },
    "system_health": {
        "label": "System health indicators",
        "source": "integrations.Integration.status, finance/insurance expiry dates",
        "calculation": "Integration status counts and expiring insurer licences where the underlying dates exist.",
    },
    "organization_comparison": {
        "label": "Organization comparison",
        "source": "insurance.Insurer, insurance.Application, insurance.Policy, analytics.MarketplaceEvent",
        "calculation": "Platform-admin-only comparisons using real insurer-scoped counts; no confidential documents or internal notes are included.",
    },
}

REPORT_DEFINITIONS = {
    "customer_acquisition": {
        "label": "Customer acquisition",
        "description": "New customers by acquisition channel and month.",
        "metrics": ["customers_total", "new_customers", "customer_acquisition_trend"],
    },
    "applications": {
        "label": "Applications",
        "description": "Application volume and current workflow status.",
        "metrics": ["applications_total", "applications_pending", "applications_approved", "applications_rejected"],
    },
    "policy_issuance": {
        "label": "Policy issuance",
        "description": "Issued, active and expiring policies.",
        "metrics": ["policies_issued", "active_policies", "expiring_policies"],
    },
    "broker_performance": {
        "label": "Broker performance",
        "description": "Broker referral funnel using distinct referral, registration, quotation, application and policy counts.",
        "metrics": [
            "broker_referrals",
            "broker_registered_customers",
            "broker_quotations",
            "broker_applications",
            "broker_policies_issued",
            "broker_conversion_rate",
        ],
    },
    "employee_productivity": {
        "label": "Employee productivity",
        "description": "Transparent workflow activity indicators, not a performance score.",
        "metrics": [
            "employee_assigned",
            "employee_processed",
            "employee_approved_rejected",
            "employee_outstanding",
            "employee_average_handling_days",
        ],
    },
    "product_performance": {
        "label": "Product performance",
        "description": "Real marketplace events and workflow conversion by product.",
        "metrics": [
            "product_views",
            "deal_impressions",
            "customer_enquiries",
            "product_quote_requests",
            "product_applications",
            "product_policies_issued",
            "product_conversion_rate",
        ],
    },
    "claims_operations": {
        "label": "Claims operations",
        "description": "Claims lifecycle counts, workload and duration.",
        "metrics": [
            "claims_total",
            "claims_new",
            "claims_under_review",
            "claims_awaiting_documents",
            "claims_assigned",
            "claims_approved",
            "claims_rejected",
            "claims_closed",
            "claims_settled",
            "claims_average_processing_days",
        ],
    },
    "payment_activity": {
        "label": "Payment activity",
        "description": "Verified payment records, refunds and existing commission records without accounting recognition.",
        "metrics": [
            "payments_received",
            "payments_verified",
            "payments_pending",
            "payments_failed",
            "refunds",
            "premiums_collected",
            "commissions",
            "payment_method_breakdown",
        ],
    },
    "marketplace_performance": {
        "label": "Marketplace performance",
        "description": "Platform marketplace and moderation activity.",
        "metrics": [
            "registered_insurers",
            "verified_insurers",
            "active_brokers",
            "published_products",
            "published_deals",
            "platform_activity_trend",
            "failed_integration_events",
        ],
    },
}


def definitions_for(report_type):
    definition = REPORT_DEFINITIONS.get(report_type, {})
    keys = definition.get("metrics", [])
    return {key: METRIC_DEFINITIONS[key] for key in keys if key in METRIC_DEFINITIONS}

import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/Layout";
import PublicLayout from "./components/PublicLayout";
import { ProtectedRoute, PublicOnlyRoute } from "./components/ProtectedRoute";

import Landing from "./pages/public/Landing";
import PublicMarketplace from "./pages/public/Marketplace";
import PublicCategory from "./pages/public/Category";
import PublicProductDetail from "./pages/public/ProductDetail";
import PublicInsurers from "./pages/public/Insurers";
import PublicInsurerDetail from "./pages/public/InsurerDetail";
import BrokerDirectory from "./pages/public/BrokerDirectory";
import BrokerContentList from "./pages/public/BrokerContentList";
import BrokerContentDetail from "./pages/public/BrokerContentDetail";
import BrokerPublisherProfile from "./pages/public/BrokerPublisherProfile";
import CatalogHome from "./pages/public/CatalogHome";
import CatalogCategory from "./pages/public/CatalogCategory";
import CatalogProductDetail from "./pages/public/CatalogProductDetail";
import CatalogCompare from "./pages/public/CatalogCompare";
import DynamicQuotationProducts from "./pages/quotation/DynamicQuotationProducts";
import DynamicQuotationStart from "./pages/quotation/DynamicQuotationStart";
import DynamicQuotationCompare from "./pages/quotation/DynamicQuotationCompare";
import DynamicQuotationDetail from "./pages/quotation/DynamicQuotationDetail";
import DynamicQuotationReview from "./pages/quotation/DynamicQuotationReview";
import DynamicQuotationConfig from "./pages/quotation/DynamicQuotationConfig";
import Login from "./pages/public/Login";
import Register from "./pages/public/Register";
import ForgotPassword from "./pages/public/ForgotPassword";
import ResetPassword from "./pages/public/ResetPassword";
import VerifyEmail from "./pages/public/VerifyEmail";
import NotFound from "./pages/public/NotFound";

import CustomerDashboard from "./pages/customer/CustomerDashboard";
import ApplicationJourney from "./pages/customer/ApplicationJourney";
import CustomerAttribution from "./pages/customer/CustomerAttribution";
import Vehicles from "./pages/customer/Vehicles";
import VehicleDetail from "./pages/customer/VehicleDetail";
import Marketplace from "./pages/customer/Marketplace";
import BrokerContentHub from "./pages/customer/BrokerContentHub";
import ProviderDashboard from "./pages/provider/ProviderDashboard";
import CRMDashboard from "./pages/provider/CRMDashboard";
import WorkQueue from "./pages/provider/WorkQueue";
import CRMCustomers from "./pages/provider/CRMCustomers";
import TeamWorkload from "./pages/provider/TeamWorkload";
import CRMApplicationDetail from "./pages/provider/CRMApplicationDetail";
import Products from "./pages/provider/Products";
import CatalogProducts from "./pages/provider/CatalogProducts";
import ProviderOnboarding from "./pages/provider/Onboarding";
import ProviderDeals from "./pages/provider/Deals";
import ProviderSettings from "./pages/provider/ProviderSettings";
import ProviderBusinessNetwork from "./pages/provider/BusinessNetwork";
import ProviderBrokerManagement from "./pages/provider/BrokerManagement";
import Workforce from "./pages/provider/Workforce";
import PaymentSettings from "./pages/provider/PaymentSettings";
import Renewals from "./pages/provider/Renewals";
import BrokerDashboard from "./pages/broker/BrokerDashboard";
import BrokerReferrals from "./pages/broker/BrokerReferrals";
import BrokerApplications from "./pages/broker/BrokerApplications";
import BrokerAppointments from "./pages/broker/BrokerAppointments";
import BrokerDocuments from "./pages/broker/BrokerDocuments";
import AcceptInvitation from "./pages/AcceptInvitation";
import InspectorDashboard from "./pages/inspector/InspectorDashboard";
import AgentDashboard from "./pages/agent/AgentDashboard";
import Commissions from "./pages/agent/Commissions";
import DealerDashboard from "./pages/dealer/DealerDashboard";
import AdminUsers from "./pages/admin/Users";
import AdminOrganizations from "./pages/admin/Organizations";
import AdminVerification from "./pages/admin/Verification";
import AdminProductModeration from "./pages/admin/ProductModeration";
import AdminCatalog from "./pages/admin/CatalogAdmin";
import AdminDynamicQuotationModeration from "./pages/admin/DynamicQuotationModeration";
import UnderwritingQueue from "./pages/underwriting/UnderwritingQueue";
import UnderwritingCase from "./pages/underwriting/UnderwritingCase";
import AdminDealModeration from "./pages/admin/DealModeration";
import AdminAttribution from "./pages/admin/Attribution";
import AuditLog from "./pages/admin/AuditLog";
import AdminSettings from "./pages/admin/Settings";

import Quotations from "./pages/Quotations";
import QuotationDetail from "./pages/QuotationDetail";
import Applications from "./pages/Applications";
import ApplicationDetail from "./pages/ApplicationDetail";
import ApplicationWorkflows from "./pages/applications/ApplicationWorkflows";
import ApplicationWorkflowStart from "./pages/applications/ApplicationWorkflowStart";
import ApplicationWorkflowDetail from "./pages/applications/ApplicationWorkflowDetail";
import Policies from "./pages/Policies";
import PolicyDetail from "./pages/PolicyDetail";
import MultilinePolicies from "./pages/MultilinePolicies";
import MultilinePolicyDetail from "./pages/MultilinePolicyDetail";
import Payments from "./pages/Payments";
import Claims from "./pages/claims/Claims";
import ClaimDetail from "./pages/claims/ClaimDetail";
import Inspections from "./pages/inspections/Inspections";
import InspectionDetail from "./pages/inspections/InspectionDetail";
import MultilineAssessments from "./pages/inspections/MultilineAssessments";
import MultilineAssessmentDetail from "./pages/inspections/MultilineAssessmentDetail";
import CashStatus from "./pages/finance/CashStatus";
import Notifications from "./pages/Notifications";
import NotificationSettings from "./pages/NotificationSettings";
import Profile from "./pages/Profile";

const AdminDashboard = lazy(() => import("./pages/admin/AdminDashboard"));
const EnterpriseDashboard = lazy(() => import("./pages/analytics/EnterpriseDashboard"));
const ReportCenter = lazy(() => import("./pages/analytics/ReportCenter"));

const CUSTOMER = ["customer"];
const PROVIDER = ["provider_admin", "provider_staff"];
const BROKER = ["broker"];
const ADMIN = ["admin", "super_admin"];
const CLAIMS = ["provider_admin", "provider_staff", "claims_officer", "admin", "super_admin"];
const INSPECTIONS = ["customer", "provider_admin", "provider_staff", "claims_officer", "inspector", "admin", "super_admin"];

export default function App() {
  return (
    <Suspense fallback={<div className="grid min-h-screen place-items-center bg-ink-50 text-sm text-ink-500">Loading…</div>}>
    <Routes>
      <Route path="/" element={<Landing />} />

      <Route element={<PublicLayout />}>
        <Route path="/marketplace" element={<PublicMarketplace />} />
        <Route path="/marketplace/brokers" element={<BrokerDirectory />} />
        <Route path="/marketplace/brokers/:brokerId" element={<BrokerPublisherProfile />} />
        <Route path="/marketplace/learn" element={<BrokerContentList contentType="educational" />} />
        <Route path="/marketplace/announcements" element={<BrokerContentList contentType="announcement" />} />
        <Route path="/marketplace/broker-content/:slug" element={<BrokerContentDetail />} />
        <Route path="/marketplace/catalog" element={<CatalogHome />} />
        <Route path="/marketplace/catalog/category/:code" element={<CatalogCategory />} />
        <Route path="/marketplace/catalog/product/:id" element={<CatalogProductDetail />} />
        <Route path="/marketplace/catalog/compare" element={<CatalogCompare />} />
        <Route path="/marketplace/quotations" element={<DynamicQuotationProducts />} />
        <Route path="/marketplace/quotations/:productId" element={<DynamicQuotationStart />} />
        <Route path="/marketplace/insurers" element={<PublicInsurers />} />
        <Route path="/marketplace/insurer/:slug" element={<PublicInsurerDetail />} />
        <Route path="/marketplace/product/:id" element={<PublicProductDetail />} />
        <Route path="/marketplace/:slug" element={<PublicCategory />} />
      </Route>

      <Route element={<PublicOnlyRoute />}>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/register/broker" element={<Register />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
      </Route>
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/verify-email" element={<VerifyEmail />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<AppShell />}>
          <Route path="/notifications" element={<Notifications />} />
          <Route path="/settings/notifications" element={<NotificationSettings />} />
          <Route path="/finance/cash-status" element={<CashStatus />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/invitations/accept" element={<AcceptInvitation />} />

            <Route path="/app/quotations" element={<DynamicQuotationReview />} />
            <Route path="/app/underwriting" element={<UnderwritingQueue />} />
            <Route path="/app/underwriting/:id" element={<UnderwritingCase />} />
            <Route path="/app/quotations/compare" element={<DynamicQuotationCompare />} />
          <Route path="/app/quotations/:id" element={<DynamicQuotationDetail />} />

          <Route element={<ProtectedRoute roles={CUSTOMER} />}>
            <Route path="/app" element={<CustomerDashboard />} />
            <Route path="/app/vehicles" element={<Vehicles />} />
            <Route path="/app/vehicles/:id" element={<VehicleDetail />} />
            <Route path="/app/marketplace" element={<Marketplace />} />
            <Route path="/app/broker-content" element={<BrokerContentHub />} />
            <Route path="/app/quotes" element={<Quotations />} />
            <Route path="/app/quotes/:id" element={<QuotationDetail />} />
            <Route path="/app/applications" element={<Applications />} />
            <Route path="/app/applications/:id/journey" element={<ApplicationJourney />} />
            <Route path="/app/applications/:id" element={<ApplicationDetail />} />
            <Route path="/app/application-workflows" element={<ApplicationWorkflows />} />
            <Route path="/app/application-workflows/new" element={<ApplicationWorkflowStart />} />
            <Route path="/app/application-workflows/:id" element={<ApplicationWorkflowDetail />} />
            <Route path="/app/policies" element={<Policies />} />
            <Route path="/app/policies/:id" element={<PolicyDetail />} />
            <Route path="/app/multiline-policies" element={<MultilinePolicies />} />
            <Route path="/app/multiline-policies/:id" element={<MultilinePolicyDetail />} />
            <Route path="/app/claims" element={<Claims />} />
            <Route path="/app/claims/:id" element={<ClaimDetail />} />
            <Route path="/app/payments" element={<Payments />} />
            <Route path="/app/attribution" element={<CustomerAttribution />} />
          </Route>

          <Route element={<ProtectedRoute roles={PROVIDER} />}>
            <Route path="/provider" element={<ProviderDashboard />} />
            <Route path="/provider/crm" element={<CRMDashboard />} />
            <Route path="/provider/crm/work-queue" element={<WorkQueue />} />
            <Route path="/provider/crm/customers" element={<CRMCustomers />} />
            <Route path="/provider/crm/team" element={<TeamWorkload />} />
            <Route path="/provider/crm/applications/:id" element={<CRMApplicationDetail />} />
            <Route path="/provider/network" element={<ProviderBusinessNetwork />} />
            <Route path="/provider/workforce" element={<Workforce />} />
            <Route path="/provider/brokers" element={<ProviderBrokerManagement />} />
            <Route path="/provider/onboarding" element={<ProviderOnboarding />} />
            <Route path="/provider/products" element={<Products />} />
            <Route path="/provider/catalog/products" element={<CatalogProducts />} />
            <Route path="/provider/deals" element={<ProviderDeals />} />
            <Route path="/provider/quotes" element={<Quotations />} />
            <Route path="/provider/quotes/:id" element={<QuotationDetail />} />
            <Route path="/provider/quotations" element={<DynamicQuotationReview />} />
            <Route path="/provider/underwriting" element={<UnderwritingQueue />} />
            <Route path="/provider/underwriting/:id" element={<UnderwritingCase />} />
            <Route path="/provider/quotation-config" element={<DynamicQuotationConfig />} />
            <Route path="/provider/applications" element={<Applications />} />
            <Route path="/provider/applications/:id" element={<ApplicationDetail />} />
            <Route path="/provider/application-workflows" element={<ApplicationWorkflows />} />
            <Route path="/provider/application-workflows/:id" element={<ApplicationWorkflowDetail />} />
            <Route path="/provider/policies" element={<Policies />} />
            <Route path="/provider/policies/:id" element={<PolicyDetail />} />
            <Route path="/provider/multiline-policies" element={<MultilinePolicies />} />
            <Route path="/provider/multiline-policies/:id" element={<MultilinePolicyDetail />} />
            <Route path="/provider/payments" element={<Payments />} />
            <Route path="/provider/payment-settings" element={<PaymentSettings />} />
            <Route path="/provider/renewals" element={<Renewals />} />
            <Route path="/provider/analytics" element={<EnterpriseDashboard dashboardType="executive" title="Executive analytics" description="Live acquisition, application and policy intelligence for this insurer." />} />
            <Route path="/provider/analytics/finance" element={<EnterpriseDashboard dashboardType="finance" title="Financial reporting" description="Verified payment, refund and existing commission records without accounting recognition." />} />
            <Route path="/provider/analytics/claims" element={<EnterpriseDashboard dashboardType="claims" title="Claims analytics" description="Claims lifecycle, category workload and processing duration from recorded claim activity." />} />
            <Route path="/provider/analytics/products" element={<EnterpriseDashboard dashboardType="product" title="Product performance" description="Marketplace engagement and workflow conversion by insurance product." />} />
            <Route path="/provider/analytics/brokers" element={<EnterpriseDashboard dashboardType="broker" title="Broker performance" description="Broker referral, registration, quotation, application and policy counts." />} />
            <Route path="/provider/analytics/employees" element={<EnterpriseDashboard dashboardType="employee" title="Employee productivity" description="Transparent workflow activity indicators for individual contributors and managers." />} />
            <Route path="/provider/reports" element={<ReportCenter />} />
            <Route path="/provider/settings" element={<ProviderSettings />} />
          </Route>

          <Route element={<ProtectedRoute roles={["inspector"]} />}>
            <Route path="/inspector" element={<InspectorDashboard />} />
            <Route path="/inspector/inspections" element={<Inspections />} />
            <Route path="/inspector/inspections/:id" element={<InspectionDetail />} />
            <Route path="/inspector/multiline-assessments" element={<MultilineAssessments />} />
            <Route path="/inspector/multiline-assessments/:id" element={<MultilineAssessmentDetail />} />
          </Route>

          <Route element={<ProtectedRoute roles={["agent"]} />}>
            <Route path="/agent" element={<AgentDashboard />} />
            <Route path="/agent/policies" element={<Policies />} />
            <Route path="/agent/policies/:id" element={<PolicyDetail />} />
            <Route path="/agent/multiline-policies" element={<MultilinePolicies />} />
            <Route path="/agent/multiline-policies/:id" element={<MultilinePolicyDetail />} />
            <Route path="/agent/commissions" element={<Commissions />} />
          </Route>

          <Route element={<ProtectedRoute roles={BROKER} />}>
            <Route path="/broker" element={<BrokerDashboard />} />
            <Route path="/broker/referrals" element={<BrokerReferrals />} />
            <Route path="/broker/applications" element={<BrokerApplications />} />
            <Route path="/broker/application-workflows" element={<ApplicationWorkflows />} />
            <Route path="/broker/application-workflows/:id" element={<ApplicationWorkflowDetail />} />
            <Route path="/broker/underwriting" element={<UnderwritingQueue />} />
            <Route path="/broker/underwriting/:id" element={<UnderwritingCase />} />
            <Route path="/broker/appointments" element={<BrokerAppointments />} />
            <Route path="/broker/documents" element={<BrokerDocuments />} />
            <Route path="/broker/analytics" element={<EnterpriseDashboard dashboardType="broker" title="Broker performance" description="Referral funnel and policy outcomes across appointed insurers." />} />
            <Route path="/broker/reports" element={<ReportCenter />} />
          </Route>

          <Route element={<ProtectedRoute roles={["dealer_admin", "dealer_staff"]} />}>
            <Route path="/dealer" element={<DealerDashboard />} />
            <Route path="/dealer/quotes" element={<Quotations />} />
            <Route path="/dealer/quotes/:id" element={<QuotationDetail />} />
            <Route path="/dealer/applications" element={<Applications />} />
            <Route path="/dealer/applications/:id" element={<ApplicationDetail />} />
          </Route>

          <Route element={<ProtectedRoute roles={ADMIN} />}>
            <Route path="/admin" element={<AdminDashboard />} />
            <Route path="/admin/users" element={<AdminUsers />} />
            <Route path="/admin/organizations" element={<AdminOrganizations />} />
            <Route path="/admin/verification" element={<AdminVerification />} />
            <Route path="/admin/products" element={<AdminProductModeration />} />
            <Route path="/admin/catalog" element={<AdminCatalog />} />
            <Route path="/admin/quotation-config" element={<AdminDynamicQuotationModeration />} />
            <Route path="/admin/underwriting" element={<UnderwritingQueue />} />
            <Route path="/admin/underwriting/:id" element={<UnderwritingCase />} />
            <Route path="/admin/application-workflows" element={<ApplicationWorkflows />} />
            <Route path="/admin/application-workflows/:id" element={<ApplicationWorkflowDetail />} />
            <Route path="/admin/multiline-policies" element={<MultilinePolicies />} />
            <Route path="/admin/multiline-policies/:id" element={<MultilinePolicyDetail />} />
            <Route path="/admin/deals" element={<AdminDealModeration />} />
            <Route path="/admin/attribution" element={<AdminAttribution />} />
            <Route path="/admin/audit" element={<AuditLog />} />
            <Route path="/admin/analytics" element={<EnterpriseDashboard dashboardType="platform" title="Platform analytics" description="Marketplace health, moderation workload, integration health and insurer comparisons." />} />
            <Route path="/admin/reports" element={<ReportCenter />} />
            <Route path="/admin/settings" element={<AdminSettings />} />
          </Route>

          <Route element={<ProtectedRoute roles={CLAIMS} />}>
            <Route path="/claims" element={<Claims />} />
            <Route path="/claims/multiline-assessments" element={<MultilineAssessments />} />
            <Route path="/claims/multiline-assessments/:id" element={<MultilineAssessmentDetail />} />
            <Route path="/claims/:id" element={<ClaimDetail />} />
          </Route>

          <Route element={<ProtectedRoute roles={INSPECTIONS} />}>
            <Route path="/inspections" element={<Inspections />} />
            <Route path="/inspections/multiline-assessments" element={<MultilineAssessments />} />
            <Route path="/inspections/multiline-assessments/:id" element={<MultilineAssessmentDetail />} />
            <Route path="/inspections/:id" element={<InspectionDetail />} />
          </Route>
        </Route>
      </Route>

      <Route path="*" element={<NotFound />} />
    </Routes>
    </Suspense>
  );
}

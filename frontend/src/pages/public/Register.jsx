import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Building2, CheckCircle2, ShieldCheck, UserRound } from "lucide-react";
import api, { getErrorMessage } from "../../api/client";
import AuthLayout from "./AuthLayout";
import { Alert, Button, Input, Modal, Select, Textarea } from "../../components/ui";
import { useToast } from "../../context/ToastContext";

const emptyForm = {
  first_name: "",
  last_name: "",
  email: "",
  phone: "",
  password: "",
  position: "",
  organization_name: "",
  trading_name: "",
  registration_number: "",
  tax_id: "",
  organization_email: "",
  organization_phone: "",
  website: "",
  address: "",
  country: "",
  county: "",
  description: "",
  broker_type: "individual",
  license_number: "",
  license_expiry_date: "",
};

export default function Register() {
  const [searchParams] = useSearchParams();
  const accountType = searchParams.get("type");
  const [type, setType] = useState(["provider", "dealer", "broker"].includes(accountType) ? accountType : "customer");
  const [form, setForm] = useState(emptyForm);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [verifyOpen, setVerifyOpen] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [otp, setOtp] = useState("");
  const [resending, setResending] = useState(false);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [resendMessage, setResendMessage] = useState("");
  const [verified, setVerified] = useState(false);
  const navigate = useNavigate();
  const toast = useToast();
  const referralCode = searchParams.get("ref") || searchParams.get("referral_code") || "";
  const referralInsurer = searchParams.get("insurer") || "";
  const [referralDetail, setReferralDetail] = useState(null);
  const [referralError, setReferralError] = useState("");
  const [referralLoading, setReferralLoading] = useState(false);
  const [consentToAttribution, setConsentToAttribution] = useState(false);

  useEffect(() => {
    if (!referralCode || type !== "customer") {
      setReferralDetail(null);
      setReferralError("");
      return;
    }
    let active = true;
    setReferralLoading(true);
    setReferralError("");
    api
      .get(`/customer-attribution/public/referrals/${encodeURIComponent(referralCode)}/`, {
        params: referralInsurer ? { insurer: referralInsurer } : {},
      })
      .then(({ data }) => {
        if (active) setReferralDetail(data);
      })
      .catch(() => {
        if (active) setReferralError("This referral link is invalid or no longer active. You can still register directly.");
      })
      .finally(() => {
        if (active) setReferralLoading(false);
      });
    return () => {
      active = false;
    };
  }, [referralCode, referralInsurer, type]);

  useEffect(() => {
    if (!resendCooldown) return undefined;
    const timer = window.setTimeout(() => setResendCooldown((current) => Math.max(0, current - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [resendCooldown]);

  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function onSubmit(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const endpoint = type === "provider" ? "/auth/register/provider/" : type === "dealer" ? "/auth/register/dealer/" : type === "broker" ? "/auth/register/broker/" : "/auth/register/customer/";
      const payload = { ...form };
      if (type === "customer") {
        ["organization_name", "trading_name", "registration_number", "tax_id", "organization_email", "organization_phone", "website", "address", "country", "county", "description", "position", "broker_type", "license_number", "license_expiry_date"].forEach((field) => delete payload[field]);
        payload.referral_code = referralCode;
        payload.insurer = referralInsurer;
        payload.consent_to_referral_attribution = consentToAttribution;
      }
      if (type === "broker") {
        ["trading_name", "tax_id", "organization_email", "organization_phone", "website", "description", "position"].forEach((field) => delete payload[field]);
        if (payload.broker_type === "individual") delete payload.organization_name;
        if (!payload.license_expiry_date) delete payload.license_expiry_date;
      }
      const { data } = await api.post(endpoint, payload);
      setResult({ ...data, type });
      setVerifyOpen(true);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function verifyEmail() {
    if (!result?.verification_token) return;
    setVerifying(true);
    try {
      await api.post("/auth/verify-email/", { token: result.verification_token });
      setVerified(true);
      toast.push("Email verified. You can now sign in.", "success");
    } catch (err) {
      toast.push(getErrorMessage(err), "error");
    } finally {
      setVerifying(false);
    }
  }

  async function verifyWithOtp() {
    if (!result?.user?.email || otp.length !== 6) return;
    setVerifying(true);
    try {
      await api.post("/auth/verify-email/", { email: result.user.email, otp });
      setVerified(true);
      toast.push("Email verified. You can now sign in.", "success");
    } catch (err) {
      toast.push(getErrorMessage(err), "error");
    } finally {
      setVerifying(false);
    }
  }

  async function resendOtp() {
    if (!result?.user?.email || resendCooldown) return;
    setResending(true);
    try {
      await api.post("/auth/verify-email/resend/", { email: result.user.email });
      setResendCooldown(60);
      setResendMessage("A new code has been sent. The previous code no longer works.");
      setOtp("");
    } catch (err) {
      toast.push(getErrorMessage(err), "error");
    } finally {
      setResending(false);
    }
  }

  return (
    <AuthLayout
      eyebrow="Create an account"
      title="Start your insurance journey"
      description="Choose a customer, insurer, dealership or broker account. Business accounts are reviewed before going live."
    >
      <div className="grid grid-cols-2 gap-2 rounded-2xl bg-ink-100/70 p-1.5 sm:grid-cols-4">
        <button
          type="button"
          onClick={() => { setType("customer"); setError(""); }}
          className={`flex items-center justify-center gap-2 rounded-xl px-2 py-2.5 text-sm font-semibold transition ${type === "customer" ? "bg-white text-ink-950 shadow-sm" : "text-ink-500 hover:text-ink-800"}`}
        >
          <UserRound className="h-4 w-4" /> Customer
        </button>
        <button
          type="button"
          onClick={() => { setType("provider"); setError(""); }}
          className={`flex items-center justify-center gap-2 rounded-xl px-2 py-2.5 text-sm font-semibold transition ${type === "provider" ? "bg-white text-ink-950 shadow-sm" : "text-ink-500 hover:text-ink-800"}`}
        >
          <Building2 className="h-4 w-4" /> Insurer
        </button>
        <button
          type="button"
          onClick={() => { setType("dealer"); setError(""); }}
          className={`flex items-center justify-center gap-2 rounded-xl px-2 py-2.5 text-sm font-semibold transition ${type === "dealer" ? "bg-white text-ink-950 shadow-sm" : "text-ink-500 hover:text-ink-800"}`}
        >
          <Building2 className="h-4 w-4" /> Dealership
        </button>
        <button
          type="button"
          onClick={() => { setType("broker"); setError(""); }}
          className={`flex items-center justify-center gap-2 rounded-xl px-2 py-2.5 text-sm font-semibold transition ${type === "broker" ? "bg-white text-ink-950 shadow-sm" : "text-ink-500 hover:text-ink-800"}`}
        >
          <ShieldCheck className="h-4 w-4" /> Broker
        </button>
      </div>

      <form onSubmit={onSubmit} className="mt-5 space-y-4">
        {error && <Alert>{error}</Alert>}
        {type === "customer" && referralCode && referralLoading && (
          <div className="rounded-2xl border border-brand-100 bg-brand-50 px-4 py-3 text-xs text-brand-900">
            Checking your referral link…
          </div>
        )}
        {type === "customer" && referralCode && referralError && <Alert>{referralError}</Alert>}
        {type === "customer" && referralDetail && (
          <div className="rounded-2xl border border-brand-100 bg-brand-50 p-4 text-xs leading-relaxed text-brand-900">
            <p className="font-bold uppercase tracking-[0.08em] text-brand-700">Broker referral</p>
            <p className="mt-1">
              {referralDetail.broker_name} referred you for {referralDetail.insurer_name}.
            </p>
            {referralDetail.label && <p className="mt-1 text-brand-700">{referralDetail.label}</p>}
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="First name" required value={form.first_name} onChange={(event) => update("first_name", event.target.value)} />
          <Input label="Last name" required value={form.last_name} onChange={(event) => update("last_name", event.target.value)} />
        </div>
        <Input label="Email address" type="email" required value={form.email} onChange={(event) => update("email", event.target.value)} placeholder="you@example.com" />
        <Input label="Phone number" value={form.phone} onChange={(event) => update("phone", event.target.value)} placeholder="+254 7XX XXX XXX" />
        <Input label="Password" type="password" required minLength={8} value={form.password} onChange={(event) => update("password", event.target.value)} hint="At least 8 characters. Avoid common or numeric-only passwords." />

        {(type === "provider" || type === "dealer") && (
          <div className="space-y-4 rounded-2xl border border-ink-100 bg-white p-4">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-brand-600" />
              <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-500">{type === "dealer" ? "Dealership details" : "Company details"}</p>
            </div>
            <Input label={type === "dealer" ? "Registered dealership name" : "Registered company name"} required value={form.organization_name} onChange={(event) => update("organization_name", event.target.value)} />
            <Input label="Trading name" value={form.trading_name} onChange={(event) => update("trading_name", event.target.value)} />
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Registration number" value={form.registration_number} onChange={(event) => update("registration_number", event.target.value)} />
              <Input label="Tax ID" value={form.tax_id} onChange={(event) => update("tax_id", event.target.value)} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Organization phone" value={form.organization_phone} onChange={(event) => update("organization_phone", event.target.value)} />
              <Input label="Organization email" type="email" value={form.organization_email} onChange={(event) => update("organization_email", event.target.value)} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Country" value={form.country} onChange={(event) => update("country", event.target.value)} placeholder="Kenya" />
              <Input label="County / region" value={form.county} onChange={(event) => update("county", event.target.value)} />
            </div>
            <Input label="Your position" value={form.position} onChange={(event) => update("position", event.target.value)} placeholder="Managing Director" />
            <Input label="Website" type="url" value={form.website} onChange={(event) => update("website", event.target.value)} placeholder="https://" />
            <Textarea label="Address" value={form.address} onChange={(event) => update("address", event.target.value)} className="min-h-[80px]" />
            <Textarea label="Description" value={form.description} onChange={(event) => update("description", event.target.value)} className="min-h-[80px]" />
          </div>
        )}

        {type === "broker" && (
          <div className="space-y-4 rounded-2xl border border-ink-100 bg-white p-4">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-brand-600" />
              <p className="text-xs font-bold uppercase tracking-[0.1em] text-ink-500">Broker details</p>
            </div>
            <Select
              label="Broker account type"
              value={form.broker_type}
              onChange={(event) => update("broker_type", event.target.value)}
              options={[
                { value: "individual", label: "Individual broker" },
                { value: "agency", label: "Brokerage agency" },
              ]}
            />
            {form.broker_type === "agency" && (
              <Input label="Registered brokerage name" required value={form.organization_name} onChange={(event) => update("organization_name", event.target.value)} />
            )}
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Licence number" required value={form.license_number} onChange={(event) => update("license_number", event.target.value)} />
              <Input label="Licence expiry date" type="date" value={form.license_expiry_date} onChange={(event) => update("license_expiry_date", event.target.value)} />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <Input label="Country" value={form.country} onChange={(event) => update("country", event.target.value)} placeholder="Kenya" />
              <Input label="County / region" value={form.county} onChange={(event) => update("county", event.target.value)} />
            </div>
            <Textarea label="Business address" value={form.address} onChange={(event) => update("address", event.target.value)} className="min-h-[80px]" />
            <p className="text-[11px] leading-relaxed text-ink-500">
              Broker verification and each insurer appointment are reviewed separately. Registration alone does not grant selling authority.
            </p>
          </div>
        )}

        {type === "customer" && referralDetail && (
          <label className="flex items-start gap-2.5 rounded-2xl border border-ink-100 bg-white p-3 text-xs leading-relaxed text-ink-600">
            <input
              type="checkbox"
              checked={consentToAttribution}
              onChange={(event) => setConsentToAttribution(event.target.checked)}
              className="mt-0.5 h-4 w-4 rounded border-ink-300 text-brand-600 focus:ring-brand-500"
              aria-label="Consent to broker attribution"
            />
            <span>
              I agree that AutoInsure Connect may record the broker who referred me and share my name, contact details,
              insurer selection, and quotation/application status with that broker and the selected insurer for this
              insurance enquiry.
            </span>
          </label>
        )}

        <label className="flex items-start gap-2.5 text-xs leading-relaxed text-ink-500">
          <input type="checkbox" required className="mt-0.5 h-4 w-4 rounded border-ink-300 text-brand-600 focus:ring-brand-500" aria-label="Platform terms" />
          <span>I agree to the platform terms and confirm that the information provided is accurate.</span>
        </label>

        <Button type="submit" className="w-full" size="lg" loading={loading}>
          Create {type === "provider" ? "provider" : type === "dealer" ? "dealership" : type === "broker" ? "broker" : "customer"} account
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-ink-500">
        Already have an account? <Link to="/login" className="link">Sign in</Link>
      </p>

      <Modal
        open={verifyOpen}
        onClose={() => {
          setVerifyOpen(false);
          if (verified) navigate("/login");
        }}
        title={verified ? "Email verified" : "Account created"}
        description={type === "provider" || type === "dealer" ? "Your organization has been submitted for verification." : type === "broker" ? "Your broker profile is pending verification. Insurer appointments are separate." : "One small step to activate your account."}
        footer={
          verified ? (
            <Button onClick={() => navigate("/login")}>Continue to sign in</Button>
          ) : (
            <>
              <Button variant="secondary" onClick={() => { setVerifyOpen(false); navigate("/login"); }}>I’ll verify later</Button>
              <Button onClick={verifyWithOtp} loading={verifying} disabled={otp.length !== 6}>Verify with code</Button>
              {result?.verification_token && (
                <Button variant="ghost" onClick={verifyEmail} loading={verifying}>Verify email now</Button>
              )}
            </>
          )
        }
      >
        <div className="space-y-4">
          <div className="flex items-start gap-3 rounded-2xl bg-brand-50 p-4 text-brand-900">
            <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0" />
            <div className="text-sm leading-relaxed">
              <p className="font-bold">{result?.user?.full_name} · {result?.user?.email}</p>
              <p className="mt-1 text-brand-800/80">{result?.message}</p>
              {(type === "provider" || type === "dealer") && result?.organization && (
                <p className="mt-2 text-xs">Organization: <span className="font-semibold">{result.organization.name}</span> · Status: {result.organization.status}</p>
              )}
              {type === "broker" && result?.broker_profile && (
                <p className="mt-2 text-xs">Broker number: <span className="font-semibold">{result.broker_profile.broker_number}</span> · Status: {result.broker_profile.status}</p>
              )}
              {result?.referral && (
                <p className="mt-2 text-xs">Broker attribution: <span className="font-semibold">{result.referral.broker_name}</span> · {result.referral.insurer_name}</p>
              )}
              {result?.referral_warning && <p className="mt-2 text-xs text-orange-700">{result.referral_warning}</p>}
            </div>
          </div>
          <Input
            label="Verification code"
            value={otp}
            onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))}
            placeholder="Enter 6-digit code"
            inputMode="numeric"
            maxLength={6}
            className="font-mono tracking-[0.4em]"
          />
          <p className="text-xs text-ink-400">We emailed a 6-digit verification code to {result?.user?.email}. It expires in 10 minutes.</p>
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="ghost" size="sm" onClick={resendOtp} loading={resending} disabled={resendCooldown > 0}>
              {resendCooldown > 0 ? `Resend available in ${resendCooldown}s` : "Resend code"}
            </Button>
            {resendMessage && <p className="text-xs text-brand-700">{resendMessage}</p>}
          </div>
          {result?.verification_token && (
            <div className="rounded-xl border border-ink-200 bg-ink-50 p-3">
              <p className="text-[10px] font-bold uppercase tracking-[0.12em] text-ink-400">Development verification token</p>
              <p className="mt-1 break-all font-mono text-[11px] text-ink-600">{result.verification_token}</p>
              <p className="mt-2 text-[10px] text-ink-400">Shown only while the backend is in DEBUG mode. A verification link has also been emailed to you.</p>
            </div>
          )}
        </div>
      </Modal>
    </AuthLayout>
  );
}

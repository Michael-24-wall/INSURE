import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { BadgeCheck, MailCheck } from "lucide-react";
import api, { getErrorMessage } from "../../api/client";
import AuthLayout from "./AuthLayout";
import { Alert, Button, Input, Spinner } from "../../components/ui";

export default function VerifyEmail() {
  const [searchParams] = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") || "");
  const [email, setEmail] = useState(searchParams.get("email") || "");
  const [otp, setOtp] = useState("");
  const [useCode, setUseCode] = useState(false);
  const [resending, setResending] = useState(false);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [resendMessage, setResendMessage] = useState("");
  const [state, setState] = useState({ status: "idle", message: "" });
  const attempted = useRef(false);

  const verifyToken = useCallback(async (value = token) => {
    if (!value) {
      setState({ status: "error", message: "Enter the verification token from your email." });
      return;
    }
    setState({ status: "loading", message: "" });
    try {
      const { data } = await api.post("/auth/verify-email/", { token: value });
      setState({ status: "success", message: data.detail });
    } catch (err) {
      setState({ status: "error", message: getErrorMessage(err) });
    }
  }, [token]);

  async function verifyOtp(event) {
    event.preventDefault();
    if (!email || otp.length !== 6) {
      setState({ status: "error", message: "Enter your email and the 6-digit code from your email." });
      return;
    }
    setState({ status: "loading", message: "" });
    try {
      const { data } = await api.post("/auth/verify-email/", { email, otp });
      setState({ status: "success", message: data.detail });
    } catch (err) {
      setState({ status: "error", message: getErrorMessage(err) });
    }
  }

  async function resendCode() {
    if (!email || resendCooldown) {
      setState({ status: "error", message: "Enter your email address first." });
      return;
    }
    setResending(true);
    try {
      await api.post("/auth/verify-email/resend/", { email });
      setResendCooldown(60);
      setResendMessage("A new code has been sent. The previous code no longer works.");
      setOtp("");
    } catch (err) {
      setState({ status: "error", message: getErrorMessage(err) });
    } finally {
      setResending(false);
    }
  }

  useEffect(() => {
    if (token && !attempted.current) {
      attempted.current = true;
      verifyToken(token);
    }
  }, [token, verifyToken]);

  useEffect(() => {
    if (!resendCooldown) return undefined;
    const timer = window.setTimeout(() => setResendCooldown((current) => Math.max(0, current - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [resendCooldown]);

  return (
    <AuthLayout eyebrow="Email verification" title="Verify your email address" description="Verification keeps your account secure and unlocks all platform features.">
      {state.status === "loading" && (
        <div className="flex items-center gap-3 rounded-2xl border border-ink-100 bg-white p-5 text-sm text-ink-500"><Spinner /> Verifying your code…</div>
      )}
      {state.status === "success" && (
        <div className="space-y-4">
          <Alert tone="success" title="Email verified">{state.message}</Alert>
          <Link to="/login"><Button className="w-full" icon={BadgeCheck}>Continue to sign in</Button></Link>
        </div>
      )}
      {state.status !== "success" && state.status !== "loading" && (
        token && !useCode ? (
          <div className="space-y-4">
            {state.status === "error" && <Alert>{state.message}</Alert>}
            <form onSubmit={(event) => { event.preventDefault(); verifyToken(); }} className="space-y-4">
              <Input label="Verification token" value={token} onChange={(event) => setToken(event.target.value)} placeholder="Paste your token" className="font-mono text-xs" />
              <Button type="submit" className="w-full" icon={MailCheck}>Verify email</Button>
            </form>
            <Button variant="ghost" className="w-full" onClick={() => setUseCode(true)}>Use a verification code instead</Button>
          </div>
        ) : (
          <form onSubmit={verifyOtp} className="space-y-4">
            {state.status === "error" && (
              <div className="space-y-2">
                <Alert>{state.message}</Alert>
                <p className="text-xs text-ink-500">The code may be invalid, expired, already used, or replaced by a newer code. Request a new code if needed.</p>
              </div>
            )}
            <Input label="Email address" type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" />
            <Input
              label="6-digit verification code"
              value={otp}
              onChange={(event) => setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))}
              placeholder="000000"
              inputMode="numeric"
              maxLength={6}
              className="font-mono text-center text-lg tracking-[0.5em]"
            />
            <Button type="submit" className="w-full" icon={MailCheck} disabled={otp.length !== 6}>Verify email</Button>
            <Button variant="secondary" className="w-full" onClick={resendCode} loading={resending} disabled={resendCooldown > 0}>
              {resendCooldown > 0 ? `Resend available in ${resendCooldown}s` : "Resend code"}
            </Button>
            {resendMessage && <p className="text-xs text-brand-700">{resendMessage}</p>}
          </form>
        )
      )}
      <p className="mt-6 text-center text-sm text-ink-500">
        <Link to="/login" className="link">Back to sign in</Link>
      </p>
    </AuthLayout>
  );
}

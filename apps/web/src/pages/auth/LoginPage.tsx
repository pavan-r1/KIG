import { useEffect, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { useAuth } from "../../context/useAuth";
import BrandLogo from "../../components/BrandLogo";
import { apiRequest } from "../../services/api";
import { login as loginApi, resendFarmerLoginOtp, verifyFarmerLoginOtp, verifyOfficerLogin, type FarmerSMSOTPStartResponse, type OTPStartResponse } from "../../services/authService";
import "./Auth.css";

export default function LoginPage() {
  const { role } = useParams();
  const navigate = useNavigate();
  const { completeLogin } = useAuth();
  const selectedRole = role === "officer" ? "officer" : "farmer";
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [otpChallenge, setOtpChallenge] = useState<OTPStartResponse | null>(null);
  const [smsOtpChallenge, setSmsOtpChallenge] = useState<FarmerSMSOTPStartResponse | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [resendSeconds, setResendSeconds] = useState(0);
  const [forgotMode, setForgotMode] = useState(false);
  const [resetChallengeId, setResetChallengeId] = useState("");
  const [resetCode, setResetCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetMessage, setResetMessage] = useState("");

  useEffect(() => {
    if (!smsOtpChallenge || resendSeconds <= 0) return;
    const timer = window.setInterval(() => setResendSeconds((seconds) => Math.max(0, seconds - 1)), 1000);
    return () => window.clearInterval(timer);
  }, [smsOtpChallenge, resendSeconds]);

  if (role === "admin") return <Navigate to="/adminlogin" replace />;

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await loginApi(phone.trim(), password);
      if (selectedRole === "farmer") {
        if (!("otp_required" in result) || result.channel !== "sms" || result.role !== "farmer") {
          throw new Error("Farmer sign-in did not request SMS verification.");
        }
        setSmsOtpChallenge(result);
        setOtpCode("");
        setResendSeconds(30);
      } else {
        if (!("requires_otp" in result)) throw new Error("Officer sign-in did not request email verification.");
        setOtpChallenge(result);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleOtpSubmit(event: FormEvent) {
    event.preventDefault();
    if (!otpChallenge) return;
    setError("");
    setLoading(true);
    try {
      const response = await verifyOfficerLogin(otpChallenge.challenge_id, otpCode.trim());
      completeLogin(response, "officer");
      navigate("/officer/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Code verification failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleFarmerSmsOtpSubmit(event: FormEvent) {
    event.preventDefault();
    if (!smsOtpChallenge) return;
    setError(""); setLoading(true);
    try {
      const response = await verifyFarmerLoginOtp(smsOtpChallenge.challenge_id, otpCode.trim());
      completeLogin(response, "farmer");
      navigate("/farmer/dashboard");
    } catch (err) { setError(err instanceof Error ? err.message : "Code verification failed."); }
    finally { setLoading(false); }
  }

  async function handleResendFarmerOtp() {
    if (!smsOtpChallenge || resendSeconds > 0 || loading) return;
    setError(""); setLoading(true);
    try {
      const refreshed = await resendFarmerLoginOtp(smsOtpChallenge.challenge_id);
      setSmsOtpChallenge(refreshed); setOtpCode(""); setResendSeconds(30);
    } catch (err) { setError(err instanceof Error ? err.message : "Could not resend the code."); }
    finally { setLoading(false); }
  }

  async function startPasswordReset(event: FormEvent) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await apiRequest<{ challenge_id: string; message: string }>("/api/v1/auth/password/forgot", {
        method: "POST", body: JSON.stringify({ phone_number: phone.trim() }),
      });
      setResetChallengeId(result.challenge_id);
      setResetMessage(result.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not request a password reset.");
    } finally {
      setLoading(false);
    }
  }

  async function finishPasswordReset(event: FormEvent) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await apiRequest<{ message: string }>("/api/v1/auth/password/reset", {
        method: "POST", body: JSON.stringify({ challenge_id: resetChallengeId, code: resetCode.trim(), new_password: newPassword }),
      });
      setResetMessage(result.message);
      setForgotMode(false);
      setResetChallengeId("");
      setResetCode("");
      setNewPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset the password.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <Link to="/" className="auth-back"><ArrowLeft size={17} /> Back to KIG</Link>
        <div className="auth-logo"><BrandLogo size={38} /></div>
        <h1>{forgotMode ? "Reset farmer password" : smsOtpChallenge ? "Verify your mobile number" : otpChallenge ? "Verify your email" : selectedRole === "farmer" ? "Farmer Login" : "Officer Login"}</h1>
        <p className="auth-subtitle">
          {forgotMode ? "We’ll send a reset code to the email registered to your farmer account." : smsOtpChallenge ? `Enter the 6-digit SMS code sent to ${smsOtpChallenge.masked_phone}.` : otpChallenge ? `Enter the 6-digit code sent to ${otpChallenge.masked_email}.` : "Welcome back to Krishi Intelligence Grid."}
        </p>

        {forgotMode ? (
          resetChallengeId ? (
            <form onSubmit={finishPasswordReset}>
              <label htmlFor="reset-code">Email verification code</label>
              <input id="reset-code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={resetCode} onChange={(e) => setResetCode(e.target.value)} required />
              <label htmlFor="new-password">New password</label>
              <input id="new-password" type="password" minLength={8} autoComplete="new-password" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required />
              {resetMessage && <p role="status" className="auth-notice">{resetMessage}</p>}
              {error && <div className="auth-error">{error}</div>}
              <button className="auth-submit" type="submit" disabled={loading}>{loading ? "Updating…" : "Reset password"}</button>
            </form>
          ) : (
            <form onSubmit={startPasswordReset}>
              <label htmlFor="reset-phone">Registered phone number</label>
              <input id="reset-phone" type="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} required />
              {error && <div className="auth-error">{error}</div>}
              <button className="auth-submit" type="submit" disabled={loading}>{loading ? "Sending code…" : "Send reset code"}</button>
            </form>
          )
        ) : smsOtpChallenge ? (
          <form onSubmit={handleFarmerSmsOtpSubmit}>
            <label htmlFor="farmer-sms-otp">6-digit SMS verification code</label>
            <input id="farmer-sms-otp" type="tel" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={otpCode} onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))} required />
            {error && <div className="auth-error" role="alert">{error}</div>}
            <button className="auth-submit" type="submit" disabled={loading || otpCode.length !== 6}>{loading ? "Verifying…" : "Verify & Login"}</button>
            <div className="auth-otp-actions"><span>{resendSeconds > 0 ? `Resend code in ${resendSeconds}s` : "Didn’t receive the code?"}</span><button className="auth-text-button" type="button" onClick={() => void handleResendFarmerOtp()} disabled={loading || resendSeconds > 0}>{loading ? "Sending…" : "Resend OTP"}</button></div>
            <button className="auth-text-button" type="button" onClick={() => { setSmsOtpChallenge(null); setOtpCode(""); setResendSeconds(0); setError(""); }}>Back</button>
          </form>
        ) : otpChallenge ? (
          <form onSubmit={handleOtpSubmit}>
            <label htmlFor="officer-otp">Email verification code</label>
            <input id="officer-otp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={otpCode} onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))} required />
            {error && <div className="auth-error">{error}</div>}
            <button className="auth-submit" type="submit" disabled={loading || otpCode.length !== 6}>{loading ? "Verifying…" : "Verify and sign in"}</button>
            <button className="auth-text-button" type="button" onClick={() => { setOtpChallenge(null); setOtpCode(""); }}>Back to sign in</button>
          </form>
        ) : (
          <form onSubmit={handleSubmit}>
            <label htmlFor="login-phone">Phone Number</label>
            <input id="login-phone" type="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Enter registered phone number" required />
            <label htmlFor="login-password">Password</label>
            <input id="login-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter your password" required />
            {error && <div className="auth-error">{error}</div>}
            {resetMessage && <p role="status" className="auth-notice">{resetMessage}</p>}
            <button className="auth-submit" type="submit" disabled={loading}>{loading ? "Signing in…" : "Login to KIG"}</button>
          </form>
        )}

        {!otpChallenge && !smsOtpChallenge && !forgotMode && selectedRole === "farmer" && <div className="auth-links">
          <button className="auth-text-button" type="button" onClick={() => { setForgotMode(true); setError(""); setResetMessage(""); }}>Forgot password?</button>
          <p className="auth-switch">New to KIG? <Link to="/register">Create an account</Link></p>
        </div>}
        {forgotMode && <button className="auth-text-button" type="button" onClick={() => { setForgotMode(false); setError(""); }}>Back to login</button>}
      </div>
    </div>
  );
}

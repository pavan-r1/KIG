import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import { useAuth } from "../../context/useAuth";
import BrandLogo from "../../components/BrandLogo";
import { startAdminLogin, verifyAdminLogin, type OTPStartResponse } from "../../services/authService";
import "./Auth.css";

export default function AdminLoginPage() {
  const navigate = useNavigate();
  const { completeLogin } = useAuth();
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [challenge, setChallenge] = useState<OTPStartResponse | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submitCredentials(event: FormEvent) {
    event.preventDefault(); setError(""); setLoading(true);
    try { setChallenge(await startAdminLogin(phone.trim(), password)); }
    catch (err) { setError(err instanceof Error ? err.message : "Administrator sign-in failed."); }
    finally { setLoading(false); }
  }

  async function submitCode(event: FormEvent) {
    event.preventDefault(); if (!challenge) return;
    setError(""); setLoading(true);
    try {
      const session = await verifyAdminLogin(challenge.challenge_id, code.trim());
      completeLogin(session, "admin");
      navigate("/admindashboard");
    } catch (err) { setError(err instanceof Error ? err.message : "Code verification failed."); }
    finally { setLoading(false); }
  }

  return <div className="auth-page"><div className="auth-card">
    <Link to="/" className="auth-back"><ArrowLeft size={17} /> Back to KIG</Link>
    <div className="auth-logo"><BrandLogo size={38} /></div>
    <h1>{challenge ? "Verify administrator email" : "Administrator sign-in"}</h1>
    <p className="auth-subtitle">{challenge ? `Enter the 6-digit code sent to ${challenge.masked_email}.` : "Secure access for KIG administrators."}</p>
    {challenge ? <form onSubmit={submitCode}>
      <label htmlFor="admin-otp">Email verification code</label>
      <input id="admin-otp" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required />
      {error && <div className="auth-error">{error}</div>}
      <button className="auth-submit" type="submit" disabled={loading || code.length !== 6}>{loading ? "Verifying…" : "Verify and continue"}</button>
      <button className="auth-text-button" type="button" onClick={() => { setChallenge(null); setCode(""); }}>Back to credentials</button>
    </form> : <form onSubmit={submitCredentials}>
      <label htmlFor="admin-phone">Registered phone number</label>
      <input id="admin-phone" type="tel" autoComplete="tel" value={phone} onChange={(e) => setPhone(e.target.value)} required />
      <label htmlFor="admin-password">Password</label>
      <input id="admin-password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
      {error && <div className="auth-error">{error}</div>}
      <button className="auth-submit" type="submit" disabled={loading}>{loading ? "Sending code…" : "Continue with email code"}</button>
    </form>}
  </div></div>;
}

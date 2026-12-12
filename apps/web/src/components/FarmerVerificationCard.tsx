import { useState, type FormEvent } from "react";
import { CheckCircle2, MailCheck } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { apiRequest } from "../services/api";
import type { OTPStartResponse, User } from "../services/authService";
import "./FarmerVerificationCard.css";

export default function FarmerVerificationCard() {
  const { token, user, updateUser } = useAuth();
  const [challenge, setChallenge] = useState<OTPStartResponse | null>(null);
  const [code, setCode] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!user || user.is_verified) return null;

  async function startVerification() {
    if (!token) return;
    setBusy(true); setError(""); setMessage("");
    try { setChallenge(await apiRequest<OTPStartResponse>("/api/v1/auth/farmer/verification/start", { method: "POST" }, token)); }
    catch (err) { setError(err instanceof Error ? err.message : "Could not send a verification code."); }
    finally { setBusy(false); }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault();
    if (!token || !challenge) return;
    setBusy(true); setError("");
    try {
      const updated = await apiRequest<User>("/api/v1/auth/farmer/verification/confirm", { method: "POST", body: JSON.stringify({ challenge_id: challenge.challenge_id, code: code.trim() }) }, token);
      updateUser(updated); setMessage("Your email and farmer account are verified."); setChallenge(null);
    } catch (err) { setError(err instanceof Error ? err.message : "Could not verify this code."); }
    finally { setBusy(false); }
  }

  return <section className="fd-verification-card" aria-labelledby="fd-verification-title">
    <div><span className="fd-verification-icon"><MailCheck size={19} /></span><div><h3 id="fd-verification-title">Verify your farmer account</h3><p>{challenge ? `Enter the code sent to ${challenge.masked_email}.` : user.email ? "Verify your registered email to complete your farmer account." : "Add an email address to your KIG account before verification."}</p></div></div>
    {challenge ? <form onSubmit={confirm}><input aria-label="Email verification code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={(event) => setCode(event.target.value.replace(/\D/g, ""))} required /><button type="submit" disabled={busy || code.length !== 6}>{busy ? "Verifying…" : "Verify account"}</button></form> : user.email && <button type="button" onClick={() => void startVerification()} disabled={busy}>{busy ? "Sending…" : "Send verification code"}</button>}
    {message && <p className="fd-verification-success"><CheckCircle2 size={15} />{message}</p>}{error && <p className="fd-verification-error" role="alert">{error}</p>}
  </section>;
}

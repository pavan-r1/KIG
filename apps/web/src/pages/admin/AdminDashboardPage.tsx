import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Check, RefreshCw, ShieldAlert, UserRoundX, Users } from "lucide-react";
import DashboardLayout from "../../components/DashboardLayout";
import { useAuth } from "../../context/useAuth";
import { apiRequest } from "../../services/api";
import "./AdminDashboard.css";

type Officer = { id: number; full_name: string; email: string | null; phone_number: string; is_active: boolean; is_verified: boolean; created_at?: string };
type AuditLog = { id: number; admin_id: number; target_user_id: number; action: string; details: string | null; created_at: string };
type NewOfficer = { full_name: string; phone_number: string; email: string; password: string; preferred_language: string };

export default function AdminDashboardPage() {
  const { token } = useAuth();
  const [officers, setOfficers] = useState<Officer[]>([]);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [addingOfficer, setAddingOfficer] = useState(false);
  const [newOfficer, setNewOfficer] = useState<NewOfficer>({ full_name: "", phone_number: "", email: "", password: "", preferred_language: "en" });

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true); setError("");
    const [officerResult, logResult] = await Promise.allSettled([
      apiRequest<Officer[]>("/api/v1/admin/officers/pending", {}, token),
      apiRequest<AuditLog[]>("/api/v1/admin/audit-logs", {}, token),
    ]);
    if (officerResult.status === "fulfilled") setOfficers(officerResult.value);
    else setError(officerResult.reason instanceof Error ? officerResult.reason.message : "Could not load pending officers.");
    if (logResult.status === "fulfilled") setLogs(logResult.value);
    else setError((current) => current || (logResult.reason instanceof Error ? logResult.reason.message : "Could not load audit logs."));
    setLoading(false);
  }, [token]);

  useEffect(() => {
    const task = Promise.resolve().then(refresh);
    return () => { void task; };
  }, [refresh]);

  async function decide(officer: Officer, decision: "approve" | "reject") {
    if (!token) return;
    if (decision === "reject" && !window.confirm(`Reject and deactivate ${officer.full_name}'s officer account?`)) return;
    setBusyId(officer.id); setError(""); setNotice("");
    try {
      await apiRequest<Officer>(`/api/v1/admin/officers/${officer.id}/${decision}`, { method: "PATCH" }, token);
      setNotice(`${officer.full_name} was ${decision === "approve" ? "approved" : "rejected"}.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : `Could not ${decision} this officer.`);
    } finally { setBusyId(null); }
  }

  async function addOfficer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setAddingOfficer(true); setError(""); setNotice("");
    try {
      const created = await apiRequest<Officer>("/api/v1/auth/officers", {
        method: "POST",
        body: JSON.stringify({ ...newOfficer, email: newOfficer.email.trim(), phone_number: newOfficer.phone_number.trim() }),
      }, token);
      setNotice(`${created.full_name} was added. The account is awaiting approval.`);
      setNewOfficer({ full_name: "", phone_number: "", email: "", password: "", preferred_language: "en" });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the officer.");
    } finally { setAddingOfficer(false); }
  }

  return <DashboardLayout role="admin" title="Administration Console" subtitle="Review officer access requests and inspect the administrative audit trail.">
    <div className="admin-console-actions"><button type="button" onClick={() => void refresh()} disabled={loading}><RefreshCw size={16} />{loading ? "Refreshing…" : "Refresh data"}</button></div>
    {error && <div className="admin-alert error" role="alert">{error}</div>}
    {notice && <div className="admin-alert success" role="status">{notice}</div>}
    <section className="admin-panel" id="add-officer">
      <div className="admin-panel-heading"><div><span>STAFF MANAGEMENT</span><h2>Add officer</h2><p>Create an officer account; it will appear in the pending approval queue.</p></div><Users size={21} /></div>
      <form className="admin-officer-form" onSubmit={(event) => void addOfficer(event)}>
        <label>Full name<input required minLength={2} maxLength={150} value={newOfficer.full_name} onChange={(event) => setNewOfficer((old) => ({ ...old, full_name: event.target.value }))} /></label>
        <label>Phone number<input required type="tel" pattern="\+?[0-9]{10,19}" value={newOfficer.phone_number} onChange={(event) => setNewOfficer((old) => ({ ...old, phone_number: event.target.value }))} /></label>
        <label>Email address<input required type="email" value={newOfficer.email} onChange={(event) => setNewOfficer((old) => ({ ...old, email: event.target.value }))} /></label>
        <label>Temporary password<input required type="password" minLength={12} maxLength={128} autoComplete="new-password" value={newOfficer.password} onChange={(event) => setNewOfficer((old) => ({ ...old, password: event.target.value }))} /><small>At least 12 characters</small></label>
        <label>Preferred language<select value={newOfficer.preferred_language} onChange={(event) => setNewOfficer((old) => ({ ...old, preferred_language: event.target.value }))}><option value="en">English</option><option value="kn">Kannada</option><option value="hi">Hindi</option><option value="te">Telugu</option><option value="ta">Tamil</option><option value="ml">Malayalam</option><option value="mr">Marathi</option><option value="bn">Bengali</option><option value="gu">Gujarati</option><option value="pa">Punjabi</option><option value="or">Odia</option><option value="ur">Urdu</option></select></label>
        <button type="submit" disabled={addingOfficer}>{addingOfficer ? "Adding officer…" : "Add officer"}</button>
      </form>
    </section>
    <section id="pending-officers" className="admin-panel">
      <div className="admin-panel-heading"><div><span>ACCESS MANAGEMENT</span><h2>Pending officers</h2><p>Approve verified staff or reject and deactivate an account.</p></div><span className="admin-count"><Users size={16} />{officers.length}</span></div>
      {loading ? <p className="admin-empty">Loading officer requests…</p> : officers.length === 0 ? <div className="admin-empty-state"><Check size={20} /><p>No officer accounts are waiting for approval.</p></div> : <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>Name</th><th>Phone</th><th>Email</th><th>Actions</th></tr></thead><tbody>{officers.map((officer) => <tr key={officer.id}><td>{officer.full_name}</td><td>{officer.phone_number}</td><td>{officer.email || "No email"}</td><td><div className="admin-row-actions"><button type="button" className="approve" onClick={() => void decide(officer, "approve")} disabled={busyId === officer.id}><Check size={15} />Approve</button><button type="button" className="reject" onClick={() => void decide(officer, "reject")} disabled={busyId === officer.id}><UserRoundX size={15} />Reject</button></div></td></tr>)}</tbody></table></div>}
    </section>
    <section id="audit-logs" className="admin-panel">
      <div className="admin-panel-heading"><div><span>ACCOUNTABILITY</span><h2>Recent audit logs</h2><p>Latest administrative actions recorded by KIG.</p></div><ShieldAlert size={21} /></div>
      {loading ? <p className="admin-empty">Loading audit history…</p> : logs.length === 0 ? <p className="admin-empty">No administrative actions have been recorded yet.</p> : <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>Time</th><th>Action</th><th>Admin ID</th><th>Target user</th><th>Details</th></tr></thead><tbody>{logs.map((log) => <tr key={log.id}><td>{new Date(log.created_at).toLocaleString()}</td><td><span className="admin-action-tag">{log.action.replaceAll("_", " ")}</span></td><td>{log.admin_id}</td><td>{log.target_user_id}</td><td>{log.details || "—"}</td></tr>)}</tbody></table></div>}
    </section>
  </DashboardLayout>;
}

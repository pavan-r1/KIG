import { useCallback, useEffect, useState } from "react";
import { Check, RefreshCw, ShieldCheck } from "lucide-react";
import DashboardLayout from "../../../components/DashboardLayout";
import { useAuth } from "../../../context/useAuth";
import { API_BASE_URL, apiRequest } from "../../../services/api";
import "./FarmerVerificationPage.css";

type Farmer = {
  id: number;
  full_name: string;
  phone_number: string;
  email: string | null;
  created_at: string;
  village: string | null;
  taluk: string | null;
  district: string | null;
  state: string;
  postal_code: string | null;
  total_land_acres: number | string | null;
  lands: { id: number; survey_number: string | null; village: string; taluk: string; district: string; area_acres: number | string; documents: { id: number; document_type: string; original_filename: string }[] }[];
};

export default function FarmerVerificationPage() {
  const { token } = useAuth();
  const [farmers, setFarmers] = useState<Farmer[]>([]);
  const [loading, setLoading] = useState(Boolean(token));
  const [busyId, setBusyId] = useState<number | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      setFarmers(await apiRequest<Farmer[]>("/api/v1/farmer/officer/verification/pending", {}, token));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load farmer verification requests.");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => { void Promise.resolve().then(refresh); }, [refresh]);

  async function verify(farmer: Farmer) {
    if (!token) return;
    setBusyId(farmer.id);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/api/v1/farmer/officer/verification/${farmer.id}/verify`, { method: "PATCH" }, token);
      setFarmers((items) => items.filter((item) => item.id !== farmer.id));
      setNotice(`${farmer.full_name}'s account is verified.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not verify this farmer.");
    } finally {
      setBusyId(null);
    }
  }

  async function downloadDocument(farmer: Farmer, document: Farmer["lands"][number]["documents"][number]) {
    if (!token) return;
    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/farmer/officer/verification/${farmer.id}/documents/${document.id}/download`, { headers: { Authorization: `Bearer ${token}` } });
      if (!response.ok) throw new Error("Could not download this document.");
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = window.document.createElement("a");
      link.href = url; link.download = document.original_filename; link.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not download this document.");
    }
  }

  return <DashboardLayout role="officer" title="Farmer Verification" subtitle="Review farmer profile and location details before confirming account verification.">
    <div className="farmer-verification-actions"><button type="button" onClick={() => void refresh()} disabled={loading}><RefreshCw size={16} />{loading ? "Refreshing…" : "Refresh queue"}</button></div>
    {error && <p className="farmer-verification-alert error" role="alert">{error}</p>}
    {notice && <p className="farmer-verification-alert success" role="status">{notice}</p>}
    {loading ? <p className="farmer-verification-empty">Loading farmer requests…</p> : farmers.length === 0 ? <div className="farmer-verification-empty"><ShieldCheck size={22} /><p>No farmer accounts are waiting for verification.</p></div> : <div className="farmer-verification-grid">
      {farmers.map((farmer) => <article className="farmer-verification-card" key={farmer.id}>
        <div className="farmer-verification-card-head"><div><span>FARMER ACCOUNT · #{farmer.id}</span><h2>{farmer.full_name}</h2></div><span className="farmer-verification-pending">Pending</span></div>
        <dl>
          <div><dt>Phone</dt><dd>{farmer.phone_number}</dd></div>
          <div><dt>Email</dt><dd>{farmer.email || "Not provided"}</dd></div>
          <div><dt>Village</dt><dd>{farmer.village || "Not provided"}</dd></div>
          <div><dt>Taluk</dt><dd>{farmer.taluk || "Not provided"}</dd></div>
          <div><dt>District / State</dt><dd>{[farmer.district, farmer.state].filter(Boolean).join(", ")}</dd></div>
          <div><dt>Postal code</dt><dd>{farmer.postal_code || "Not provided"}</dd></div>
          <div><dt>Registered land</dt><dd>{farmer.total_land_acres ?? "Not provided"}{farmer.total_land_acres != null ? " acres" : ""}</dd></div>
          <div><dt>Registered</dt><dd>{new Date(farmer.created_at).toLocaleDateString()}</dd></div>
        </dl>
        {farmer.lands.map((land) => <section className="farmer-verification-land" key={land.id}>
          <strong>{land.survey_number ? `Survey ${land.survey_number}` : "Land parcel"} · {land.area_acres} acres</strong>
          <small>{[land.village, land.taluk, land.district].filter(Boolean).join(", ")}</small>
          {land.documents.length ? <ul>{land.documents.map((document) => <li key={document.id}><span>{document.document_type.replaceAll("_", " ")}</span><button type="button" onClick={() => void downloadDocument(farmer, document)}>{document.original_filename}</button></li>)}</ul> : <small>No land documents attached.</small>}
        </section>)}
        <button className="farmer-verification-confirm" type="button" onClick={() => void verify(farmer)} disabled={busyId === farmer.id}><Check size={16} />{busyId === farmer.id ? "Verifying…" : "Verify farmer"}</button>
      </article>)}
    </div>}
  </DashboardLayout>;
}

import { useEffect, useState } from "react";
import DashboardLayout from "../../../components/DashboardLayout";
import { apiRequest } from "../../../services/api";
import { useAuth } from "../../../context/useAuth";
import "./ClaimReports.css";

type ReportsSummary = {
  total_claims: number;
  total_estimated_loss: number;
  status_distribution: Record<string, { count: number; loss_amount: number }>;
  risk_distribution: Record<string, number>;
  document_verification: Record<string, number>;
};

function BarGroup({ title, data }: { title: string; data: Record<string, number> }) {
  const entries = Object.entries(data);
  const max = Math.max(1, ...entries.map(([, value]) => value));
  return <section className="report-chart" aria-label={title}>
    <h2>{title}</h2>
    {entries.length ? entries.map(([label, value]) => <div className="report-bar-row" key={label}>
      <span>{label.replaceAll("_", " ")}</span>
      <div className="report-bar-track"><div className="report-bar-fill" style={{ width: `${Math.max(value ? 4 : 0, value / max * 100)}%` }} /></div>
      <strong>{value}</strong>
    </div>) : <p>No records available.</p>}
  </section>;
}

export default function ClaimReportsPage() {
  const { token } = useAuth();
  const [summary, setSummary] = useState<ReportsSummary | null>(null);
  const [loading, setLoading] = useState(Boolean(token));
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    let active = true;
    apiRequest<ReportsSummary>("/api/v1/insurance/officer/reports/summary", {}, token)
      .then((data) => { if (active) setSummary(data); })
      .catch((err: unknown) => { if (active) setError(err instanceof Error ? err.message : "Could not load reports."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [token]);

  const statuses = summary?.status_distribution ?? {};
  return <DashboardLayout role="officer" title="Claim Reports" subtitle="Claim outcomes, risk assessments and document verification metrics.">
    {loading ? <p>Loading reports...</p> : error ? <p role="alert">{error}</p> : summary ? <>
      <section className="reports-grid">
        <div className="report-card"><span>Total Claims</span><strong>{summary.total_claims}</strong></div>
        <div className="report-card"><span>Total Estimated Loss</span><strong>₹{summary.total_estimated_loss.toLocaleString("en-IN")}</strong></div>
        <div className="report-card"><span>Assessed Claims</span><strong>{summary.total_claims - (summary.risk_distribution.unassessed ?? 0)}</strong></div>
      </section>
      <section className="reports-charts">
        <BarGroup title="Claim status" data={Object.fromEntries(Object.entries(statuses).map(([key, value]) => [key, value.count]))} />
        <BarGroup title="Estimated loss by status (₹)" data={Object.fromEntries(Object.entries(statuses).map(([key, value]) => [key, Math.round(value.loss_amount)]))} />
        <BarGroup title="AI risk score bands" data={summary.risk_distribution} />
        <BarGroup title="Document verification" data={summary.document_verification} />
      </section>
    </> : <p>No report data available.</p>}
  </DashboardLayout>;
}

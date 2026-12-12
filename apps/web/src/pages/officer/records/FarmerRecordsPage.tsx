import { useEffect, useState } from "react";
import DashboardLayout from "../../../components/DashboardLayout";
import { apiRequest } from "../../../services/api";
import { useAuth } from "../../../context/useAuth";
import "./FarmerRecords.css";

type OfficerClaimItem = {
  id: number;
  claim_number: string;
  farmer_id: number;
  crop_id: number;
  status: string;
};

export default function FarmerRecordsPage() {
  const { token } = useAuth();
  const [items, setItems] = useState<OfficerClaimItem[]>([]);
  const [loading, setLoading] = useState(() => Boolean(token));
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;

    let active = true;

    apiRequest<OfficerClaimItem[] | { claims?: OfficerClaimItem[] }>(
      "/api/v1/insurance/officer/claims",
      {},
      token
    )
      .then((res) => {
        if (!active) return;
        setItems(Array.isArray(res) ? res : res.claims ?? []);
        setError("");
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Failed to load records."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [token]);

  return (
    <DashboardLayout
      role="officer"
      title="Farmer Records"
      subtitle="Inspect farmer IDs, linked crops, and claim reference records."
    >
      <section className="records-panel">
        {loading && <p>Loading records...</p>}
        {error && <p className="records-error">{error}</p>}
        {!loading && !error && items.length === 0 && (
          <p>No farmer claim records available yet.</p>
        )}
        {!loading && items.length > 0 && (
          <table className="records-table">
            <thead>
              <tr>
                <th>Claim Number</th>
                <th>Farmer ID</th>
                <th>Crop ID</th>
                <th>Current Status</th>
              </tr>
            </thead>
            <tbody>
              {items.map((row) => (
                <tr key={row.id}>
                  <td>{row.claim_number}</td>
                  <td>#{row.farmer_id}</td>
                  <td>#{row.crop_id}</td>
                  <td>{row.status.replaceAll("_", " ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </DashboardLayout>
  );
}

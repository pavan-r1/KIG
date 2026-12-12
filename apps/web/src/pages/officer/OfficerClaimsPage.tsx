
import {
  useCallback,
  useEffect,
  useState,
  type FormEvent,
} from "react";

import { apiRequest, API_BASE_URL } from "../../services/api";
import { useAuth } from "../../context/useAuth";
import DashboardLayout from "../../components/DashboardLayout";
import "./OfficerClaims.css";
type FarmerDetails = {
  claim_id: number;
  claim_number: string;
  claim_submission: {
    policy_number: string | null;
    insurance_provider: string | null;
    incident_type: string;
    incident_description: string | null;
    estimated_loss_amount: number | string | null;
    status: string;
    submitted_at: string;
    updated_at: string;
  };

  farmer: {
    id: number;
    user_id: number;
    full_name: string;
    phone_number: string;
    email: string | null;
    father_or_guardian_name: string | null;
    village: string | null;
    taluk: string | null;
    district: string | null;
    state: string;
    postal_code: string | null;
    total_land_acres: number | string | null;
  };

  lands: {
    id: number;
    survey_number: string | null;
    village: string;
    taluk: string;
    district: string;
    state: string;
    area_acres: number | string;
    soil_type: string | null;
    irrigation_source: string | null;
    created_at: string;
  }[];

  claimed_crop: {
    id: number;
    land_id: number;
    season_id: number | null;
    crop_name: string;
    crop_variety: string | null;
    sowing_date: string | null;
    expected_harvest_date: string | null;
    cultivated_area_acres: number | string;
    status: string;
    land: {
      survey_number: string | null;
      village: string;
      taluk: string;
      district: string;
      area_acres: number | string;
    } | null;
  };
};
type Claim = {
  id: number;
  claim_number: string;
  farmer_id: number;
  crop_id: number;
  policy_number: string | null;
  insurance_provider: string | null;
  incident_type: string;
  incident_description: string | null;
  estimated_loss_amount: number | string | null;
  status: string;
  ai_risk_score: number | null;
  ai_assessment_summary: string | null;
  submitted_at: string;
  updated_at: string;
};

type ClaimDocument = {
  id: number;
  claim_id: number;
  document_type: string;
  original_filename: string;
  mime_type: string | null;
  uploaded_at: string;
  upload_latitude?: number | null;
  upload_longitude?: number | null;
  upload_gps_accuracy_meters?: number | null;
  upload_location_captured_at?: string | null;
  upload_location_source?: string | null;
  upload_location_consent?: boolean;
  verification_status?: string;
  verification_remarks?: string | null;
  verified_at?: string | null;
};

type Assessment = {
  claim_id?: number;
  claim_number?: string;
  risk_score: number;
  risk_level?: string;
  model_type?: string;
  explanation?: string;
  warning?: string;
  features_used?: Record<string, number>;
};

type DocumentReview = {
  status: "verified" | "rejected";
  remarks: string;
};

const REVIEW_STATUSES = [
  { value: "under_review", label: "Under Review" },
  {
    value: "more_information_required",
    label: "More Information Required",
  },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

function formatDate(value: string) {
  if (!value) return "â€”";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return value;

  return date.toLocaleString("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function formatAmount(value: number | string | null) {
  if (value === null || value === undefined || value === "") {
    return "Not provided";
  }

  const amount = Number(value);

  if (!Number.isFinite(amount)) return String(value);

  return `â‚¹${amount.toLocaleString("en-IN")}`;
}

function getErrorMessage(error: unknown) {
  return error instanceof Error
    ? error.message
    : "Something went wrong. Please try again.";
}

function getStatusLabel(status: string) {
  return status.replaceAll("_", " ");
}

export default function OfficerClaimsPage() {
  const { token } = useAuth();
    const [farmerDetails, setFarmerDetails] =
  useState<FarmerDetails | null>(null);

const [farmerDetailsLoading, setFarmerDetailsLoading] =
  useState(false);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [selectedClaim, setSelectedClaim] = useState<Claim | null>(null);
  const [documents, setDocuments] = useState<ClaimDocument[]>([]);

  const [loading, setLoading] = useState(true);
  const [detailsLoading, setDetailsLoading] = useState(false);

  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [reviewStatus, setReviewStatus] = useState("under_review");
  const [reviewRemarks, setReviewRemarks] = useState("");

  const [documentReviews, setDocumentReviews] = useState<
    Record<number, DocumentReview>
  >({});

  const [assessment, setAssessment] = useState<Assessment | null>(null);

  const [assessmentLoading, setAssessmentLoading] = useState(false);
  const [actionLoading, setActionLoading] = useState(false);
  const [documentActionId, setDocumentActionId] = useState<number | null>(
    null
  );

  // --------------------------------------------------
  // LOAD ALL CLAIMS
  // --------------------------------------------------

  const loadClaims = useCallback(async () => {
    if (!token) {
      setLoading(false);
      return;
    }

    setLoading(true);
    setError("");

    try {
      const result = await apiRequest<
        Claim[] | { claims?: Claim[] }
      >(
        "/api/v1/insurance/officer/claims",
        {},
        token
      );

      const items = Array.isArray(result)
        ? result
        : result.claims ?? [];

      setClaims(items);

      setSelectedClaim((current) => {
        if (!current) return null;

        return (
          items.find((claim) => claim.id === current.id) ?? null
        );
      });
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!token) return;
    let active = true;

    apiRequest<Claim[] | { claims?: Claim[] }>(
      "/api/v1/insurance/officer/claims",
      {},
      token
    )
      .then((result) => {
        if (!active) return;
        const items = Array.isArray(result) ? result : result.claims ?? [];
        setClaims(items);
        setSelectedClaim((current) =>
          current ? items.find((claim) => claim.id === current.id) ?? null : null
        );
        setError("");
      })
      .catch((err) => {
        if (!active) return;
        setError(getErrorMessage(err));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [token]);

  // --------------------------------------------------
  // LOAD DOCUMENTS FOR SELECTED CLAIM
  // --------------------------------------------------

  const loadDocuments = useCallback(
    async (claimId: number) => {
      if (!token) return;

      setDetailsLoading(true);
      setDocuments([]);
      setAssessment(null);
      setDocumentReviews({});
      setError("");

      try {
        const result = await apiRequest<
          ClaimDocument[] | { documents?: ClaimDocument[] }
        >(
          `/api/v1/insurance/officer/claims/${claimId}/documents`,
          {},
          token
        );

        const items = Array.isArray(result)
          ? result
          : result.documents ?? [];

        setDocuments(items);
      } catch (err) {
        setError(getErrorMessage(err));
      } finally {
        setDetailsLoading(false);
      }
    },
    [token]
  );

  // --------------------------------------------------
  // SELECT CLAIM
  // --------------------------------------------------

  async function selectClaim(claim: Claim) {
  setSelectedClaim(claim);

  setReviewStatus(
    claim.status === "submitted"
      ? "under_review"
      : claim.status
  );

  setReviewRemarks("");
  setAssessment(null);
  setDocumentReviews({});
  setFarmerDetails(null);

  await Promise.all([
    loadDocuments(claim.id),
    loadFarmerDetails(claim.id),
  ]);
}
{/* FARMER INFORMATION */}

<div className="oc-section">
  <h3>Farmer Information</h3>

  {farmerDetailsLoading ? (
    <p className="oc-empty">
      Loading farmer information...
    </p>
  ) : farmerDetails ? (
    <>
      <div className="oc-detail-grid">
        <div>
          <span>Farmer Name</span>
          <strong>{farmerDetails.farmer.full_name}</strong>
        </div>

        <div>
          <span>Phone Number</span>
          <strong>{farmerDetails.farmer.phone_number}</strong>
        </div>

        <div>
          <span>Email</span>
          <strong>{farmerDetails.farmer.email || "Not provided"}</strong>
        </div>

        <div>
          <span>Guardian Name</span>
          <strong>
            {farmerDetails.farmer.father_or_guardian_name || "Not provided"}
          </strong>
        </div>

        <div>
          <span>Village</span>
          <strong>{farmerDetails.farmer.village || "Not provided"}</strong>
        </div>

        <div>
          <span>Taluk</span>
          <strong>{farmerDetails.farmer.taluk || "Not provided"}</strong>
        </div>

        <div>
          <span>District</span>
          <strong>{farmerDetails.farmer.district || "Not provided"}</strong>
        </div>

        <div>
          <span>Total Registered Land</span>
          <strong>
            {farmerDetails.farmer.total_land_acres ?? "Not provided"} acres
          </strong>
        </div>
      </div>

      <h3>Registered Land Records</h3>

      {farmerDetails.lands.length === 0 ? (
        <p className="oc-empty">No land records found.</p>
      ) : (
        <div className="oc-document-list">
          {farmerDetails.lands.map((land) => (
            <div className="oc-document-card" key={land.id}>
              <strong>
                Survey Number: {land.survey_number || "Not provided"}
              </strong>

              <p>
                {land.village}, {land.taluk}, {land.district}
              </p>

              <div className="oc-detail-grid">
                <div>
                  <span>Land Area</span>
                  <strong>{land.area_acres} acres</strong>
                </div>

                <div>
                  <span>Soil Type</span>
                  <strong>{land.soil_type || "Not provided"}</strong>
                </div>

                <div>
                  <span>Irrigation Source</span>
                  <strong>
                    {land.irrigation_source || "Not provided"}
                  </strong>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      <h3>Crop Linked to This Claim</h3>

      <div className="oc-assessment">
        <div className="oc-detail-grid">
          <div>
            <span>Crop Name</span>
            <strong>{farmerDetails.claimed_crop.crop_name}</strong>
          </div>

          <div>
            <span>Crop Variety</span>
            <strong>
              {farmerDetails.claimed_crop.crop_variety || "Not provided"}
            </strong>
          </div>

          <div>
            <span>Cultivated Area</span>
            <strong>
              {farmerDetails.claimed_crop.cultivated_area_acres} acres
            </strong>
          </div>

          <div>
            <span>Crop Status</span>
            <strong>{farmerDetails.claimed_crop.status}</strong>
          </div>

          <div>
            <span>Sowing Date</span>
            <strong>
              {farmerDetails.claimed_crop.sowing_date || "Not provided"}
            </strong>
          </div>

          <div>
            <span>Expected Harvest</span>
            <strong>
              {farmerDetails.claimed_crop.expected_harvest_date || "Not provided"}
            </strong>
          </div>
        </div>
      </div>

      <h3>Policy & Incident Submission</h3>
      <div className="oc-assessment">
        <div className="oc-detail-grid">
          <div><span>Policy Number</span><strong>{farmerDetails.claim_submission.policy_number || "Not provided"}</strong></div>
          <div><span>Insurance Provider</span><strong>{farmerDetails.claim_submission.insurance_provider || "Not provided"}</strong></div>
          <div><span>Incident Type</span><strong>{farmerDetails.claim_submission.incident_type}</strong></div>
          <div><span>Estimated Loss</span><strong>{farmerDetails.claim_submission.estimated_loss_amount == null ? "Not provided" : `₹${Number(farmerDetails.claim_submission.estimated_loss_amount).toLocaleString("en-IN")}`}</strong></div>
          <div><span>Claim Status</span><strong>{getStatusLabel(farmerDetails.claim_submission.status)}</strong></div>
          <div><span>Submitted</span><strong>{formatDate(farmerDetails.claim_submission.submitted_at)}</strong></div>
        </div>
        <p>{farmerDetails.claim_submission.incident_description || "No additional incident description provided."}</p>
      </div>
    </>
  ) : (
    <p className="oc-empty">
      Farmer information could not be loaded.
    </p>
  )}
</div>

  // --------------------------------------------------
  // UPDATE CLAIM REVIEW
  // --------------------------------------------------

  async function submitReview(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault();

    if (!token || !selectedClaim) return;

    setActionLoading(true);
    setError("");
    setNotice("");

    try {
      const updated = await apiRequest<Claim>(
        `/api/v1/insurance/officer/claims/${selectedClaim.id}/review`,
        {
          method: "PATCH",
          body: JSON.stringify({
            status: reviewStatus,
            remarks: reviewRemarks.trim() || null,
          }),
        },
        token
      );

      setSelectedClaim(updated);

      setClaims((previous) =>
        previous.map((claim) =>
          claim.id === updated.id ? updated : claim
        )
      );

      setNotice("Claim review status updated successfully.");
      setReviewRemarks("");
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setActionLoading(false);
    }
  }

  // --------------------------------------------------
  // UPDATE INDIVIDUAL DOCUMENT REVIEW
  // --------------------------------------------------

  function updateDocumentReview(
    documentId: number,
    field: keyof DocumentReview,
    value: string
  ) {
    setDocumentReviews((previous) => ({
      ...previous,
      [documentId]: {
        status: previous[documentId]?.status ?? "verified",
        remarks: previous[documentId]?.remarks ?? "",
        [field]: value,
      },
    }));
  }

  async function verifyDocument(documentId: number) {
    if (!token || !selectedClaim) return;

    const review = documentReviews[documentId];

    if (!review || review.remarks.trim().length < 3) {
      setError(
        "Please enter verification remarks (minimum 3 characters)."
      );
      return;
    }

    setDocumentActionId(documentId);
    setError("");
    setNotice("");

    try {
      await apiRequest(
        `/api/v1/insurance/officer/claims/${selectedClaim.id}/documents/${documentId}/verify`,
        {
          method: "PATCH",
          body: JSON.stringify({
            verification_status: review.status,
            verification_remarks: review.remarks.trim(),
          }),
        },
        token
      );

      setNotice(
        `Document "${documents.find((doc) => doc.id === documentId)?.original_filename ?? documentId}" updated successfully.`
      );

      setDocumentReviews((previous) => ({
        ...previous,
        [documentId]: {
          ...previous[documentId],
          remarks: "",
        },
      }));
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setDocumentActionId(null);
    }
  }

  // --------------------------------------------------
  // DOWNLOAD DOCUMENT
  // --------------------------------------------------

  async function downloadDocument(document: ClaimDocument) {
    if (!token || !selectedClaim) return;

    setDocumentActionId(document.id);
    setError("");
    setNotice("");

    try {
      const response = await fetch(
        `${API_BASE_URL}/api/v1/insurance/officer/claims/${selectedClaim.id}/documents/${document.id}/download`,
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      if (!response.ok) {
        const data = await response.json().catch(() => null);

        throw new Error(
          data?.detail || `Download failed (${response.status})`
        );
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);

      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = document.original_filename;

      window.document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();

      URL.revokeObjectURL(url);
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setDocumentActionId(null);
    }
  }

  // --------------------------------------------------
  // AI RISK ASSESSMENT
  // --------------------------------------------------

  async function runAssessment() {
    if (!token || !selectedClaim) return;

    setAssessmentLoading(true);
    setError("");
    setNotice("");

    try {
      const result = await apiRequest<Assessment>(
        `/api/v1/insurance/officer/claims/${selectedClaim.id}/assess`,
        {
          method: "POST",
        },
        token
      );

      setAssessment(result);

      setNotice("AI risk assessment completed successfully.");

      await loadClaims();
    } catch (err) {
      setError(getErrorMessage(err));
    } finally {
      setAssessmentLoading(false);
    }
  }
  async function loadFarmerDetails(claimId: number) {
  if (!token) return;

  setFarmerDetailsLoading(true);
  setFarmerDetails(null);
  setError("");

  try {
    const result = await apiRequest<FarmerDetails>(
      `/api/v1/insurance/officer/claims/${claimId}/farmer-details`,
      {},
      token
    );

    setFarmerDetails(result);
  } catch (err) {
    setError(getErrorMessage(err));
  } finally {
    setFarmerDetailsLoading(false);
  }
}
  // --------------------------------------------------
  // CLAIM STATISTICS
  // --------------------------------------------------

  const counts = {
    total: claims.length,

    submitted: claims.filter(
      (claim) => claim.status === "submitted"
    ).length,

    reviewing: claims.filter(
      (claim) => claim.status === "under_review"
    ).length,

    approved: claims.filter(
      (claim) => claim.status === "approved"
    ).length,

    rejected: claims.filter(
      (claim) => claim.status === "rejected"
    ).length,
  };

  // --------------------------------------------------
  // UI
  // --------------------------------------------------

  return (
    <DashboardLayout role="officer" title="Claims Review & Verification" subtitle="Review farmer submissions, supporting evidence, documents and risk assessments in one workspace.">
      <div className="officer-claims-page">
        <div className="oc-page-actions">
          <button type="button" className="oc-refresh-button" onClick={() => void loadClaims()} disabled={loading}>
            {loading ? "Refreshing..." : "Refresh Claims"}
          </button>
        </div>

      {/* NOTIFICATIONS */}

      {error && (
        <div className="oc-alert oc-error">
          {error}
        </div>
      )}

      {notice && (
        <div className="oc-alert oc-success">
          {notice}
        </div>
      )}

      {/* STATISTICS */}

      <section className="oc-stats-grid">

        <div className="oc-stat-card">
          <span>Total Claims</span>
          <strong>{counts.total}</strong>
        </div>

        <div className="oc-stat-card">
          <span>Submitted</span>
          <strong>{counts.submitted}</strong>
        </div>

        <div className="oc-stat-card">
          <span>Under Review</span>
          <strong>{counts.reviewing}</strong>
        </div>

        <div className="oc-stat-card">
          <span>Approved</span>
          <strong>{counts.approved}</strong>
        </div>

        <div className="oc-stat-card">
          <span>Rejected</span>
          <strong>{counts.rejected}</strong>
        </div>

      </section>

      {/* MAIN WORKSPACE */}

      <div className="oc-workspace">

        {/* CLAIM LIST */}

        <section className="oc-claims-panel">

          <div className="oc-panel-heading">
            <div>
              <h2>Insurance Claims</h2>
              <p>Select a claim to review its details.</p>
            </div>

            <span className="oc-count">
              {claims.length}
            </span>
          </div>

          {loading ? (
            <p className="oc-empty">Loading claims...</p>
          ) : claims.length === 0 ? (
            <p className="oc-empty">
              No insurance claims found.
            </p>
          ) : (
            <div className="oc-claim-list">

              {claims.map((claim) => (
                <button
                  type="button"
                  key={claim.id}
                  className={`oc-claim-item ${
                    selectedClaim?.id === claim.id ? "active" : ""
                  }`}
                  onClick={() => void selectClaim(claim)}
                >

                  <div className="oc-claim-item-top">
                    <strong>{claim.claim_number}</strong>

                    <span
                      className={`oc-status status-${claim.status}`}
                    >
                      {getStatusLabel(claim.status)}
                    </span>
                  </div>

                  <span>{claim.incident_type}</span>

                  <small>
                    Claim ID: {claim.id} Â·{" "}
                    {formatDate(claim.submitted_at)}
                  </small>

                  <b>
                    {formatAmount(claim.estimated_loss_amount)}
                  </b>

                </button>
              ))}

            </div>
          )}

        </section>

        {/* CLAIM DETAILS */}

        <section className="oc-details-panel">

          {!selectedClaim ? (

            <div className="oc-select-prompt">
              <h2>Claim Details</h2>

              <p>
                Select a claim from the list to view its information
                and take action.
              </p>
            </div>

          ) : (

            <>

              {/* SELECTED CLAIM HEADER */}

              <div className="oc-panel-heading">

                <div>
                  <span className="officer-eyebrow">
                    CLAIM #{selectedClaim.id}
                  </span>

                  <h2>{selectedClaim.claim_number}</h2>

                  <p>
                    Submitted {formatDate(selectedClaim.submitted_at)}
                  </p>
                </div>

                <span
                  className={`oc-status status-${selectedClaim.status}`}
                >
                  {getStatusLabel(selectedClaim.status)}
                </span>

              </div>

              {/* CLAIM INFORMATION */}

              <div className="oc-detail-grid">

                <div>
                  <span>Farmer ID</span>
                  <strong>{selectedClaim.farmer_id}</strong>
                </div>

                <div>
                  <span>Crop ID</span>
                  <strong>{selectedClaim.crop_id}</strong>
                </div>

                <div>
                  <span>Incident Type</span>
                  <strong>{selectedClaim.incident_type}</strong>
                </div>

                <div>
                  <span>Estimated Loss</span>
                  <strong>
                    {formatAmount(selectedClaim.estimated_loss_amount)}
                  </strong>
                </div>

                <div>
                  <span>Policy Number</span>
                  <strong>
                    {selectedClaim.policy_number || "Not provided"}
                  </strong>
                </div>

                <div>
                  <span>Insurance Provider</span>
                  <strong>
                    {selectedClaim.insurance_provider || "Not provided"}
                  </strong>
                </div>

              </div>

              {/* INCIDENT DESCRIPTION */}

              <div className="oc-description">
                <h3>Incident Description</h3>

                <p>
                  {selectedClaim.incident_description ||
                    "No description provided."}
                </p>
              </div>

              {/* DOCUMENT VERIFICATION */}

              <div className="oc-section">

                <h3>Supporting Documents</h3>

                {detailsLoading ? (

                  <p className="oc-empty">
                    Loading documents...
                  </p>

                ) : documents.length === 0 ? (

                  <p className="oc-empty">
                    No documents uploaded for this claim.
                  </p>

                ) : (

                  <div className="oc-document-list">

                    {documents.map((doc) => {

                      const review = documentReviews[doc.id] ?? {
                        status: "verified" as const,
                        remarks: "",
                      };

                      return (

                        <div
                          className="oc-document-card"
                          key={doc.id}
                        >

                          <div className="oc-document">

                            <div>
                              <strong>
                                {doc.original_filename}
                              </strong>

                              <small>
                                {doc.document_type} · {formatDate(doc.uploaded_at)}
                              </small>
                              {doc.upload_location_consent && doc.upload_latitude != null && doc.upload_longitude != null && (
                                <small className="oc-geotag">
                                  GPS: {doc.upload_latitude.toFixed(5)}, {doc.upload_longitude.toFixed(5)}
                                  {doc.upload_gps_accuracy_meters != null ? ` · ±${doc.upload_gps_accuracy_meters} m` : ""}
                                  {doc.upload_location_captured_at ? ` · ${formatDate(doc.upload_location_captured_at)}` : ""}
                                </small>
                              )}
                              {doc.verification_status && <small>Document status: {getStatusLabel(doc.verification_status)}</small>}
                            </div>

                            <button
                              type="button"
                              className="oc-secondary-button"
                              disabled={documentActionId === doc.id}
                              onClick={() =>
                                void downloadDocument(doc)
                              }
                            >
                              {documentActionId === doc.id
                                ? "Please wait..."
                                : "Download"}
                            </button>

                          </div>

                          <div className="oc-document-review">

                            <label>
                              Verification Status
                            </label>

                            <select
                              value={review.status}
                              onChange={(event) =>
                                updateDocumentReview(
                                  doc.id,
                                  "status",
                                  event.target.value
                                )
                              }
                            >
                              <option value="verified">
                                Verified
                              </option>

                              <option value="rejected">
                                Rejected
                              </option>
                            </select>

                            <label>
                              Verification Remarks
                            </label>

                            <textarea
                              minLength={3}
                              value={review.remarks}
                              placeholder="Enter document verification remarks"
                              onChange={(event) =>
                                updateDocumentReview(
                                  doc.id,
                                  "remarks",
                                  event.target.value
                                )
                              }
                            />

                            <button
                              type="button"
                              className="oc-primary-button"
                              disabled={
                                documentActionId === doc.id
                              }
                              onClick={() =>
                                void verifyDocument(doc.id)
                              }
                            >
                              {documentActionId === doc.id
                                ? "Submitting..."
                                : "Submit Verification"}
                            </button>

                          </div>

                        </div>

                      );
                    })}

                  </div>

                )}

              </div>

              {/* AI RISK ASSESSMENT */}

              <div className="oc-section">

                <div className="oc-section-heading">

                  <h3>AI Risk Assessment</h3>

                  <button
                    type="button"
                    className="oc-secondary-button"
                    onClick={() => void runAssessment()}
                    disabled={assessmentLoading}
                  >
                    {assessmentLoading
                      ? "Assessing..."
                      : "Run AI Assessment"}
                  </button>

                </div>

                {(assessment ||
                  selectedClaim.ai_assessment_summary) && (

                  <div className="oc-assessment">

                    {assessment ? (

                      <>
                        <strong>
                          Risk Score: {assessment.risk_score}
                        </strong>

                        {assessment.risk_level && (
                          <p>
                            Risk Level: {assessment.risk_level}
                          </p>
                        )}

                        {assessment.model_type && (
                          <p>
                            Model: {assessment.model_type}
                          </p>
                        )}

                        {assessment.explanation && (
                          <p>{assessment.explanation}</p>
                        )}

                        {assessment.features_used && <dl className="oc-risk-features">{Object.entries(assessment.features_used).map(([name, value]) => <div key={name}><dt>{name.replaceAll("_", " ")}</dt><dd>{value}</dd></div>)}</dl>}
                        {assessment.warning && (
                          <p>{assessment.warning}</p>
                        )}
                      </>

                    ) : (

                      <>
                        <p>
                          {selectedClaim.ai_assessment_summary}
                        </p>

                        {selectedClaim.ai_risk_score !== null && (
                          <p>
                            Stored Risk Score:{" "}
                            {selectedClaim.ai_risk_score}
                          </p>
                        )}
                      </>

                    )}

                  </div>

                )}

                <p className="oc-warning">
                  Prototype notice: This AI assessment uses a
                  prototype model trained on synthetic data.
                  It is decision-support only and must not determine
                  real insurance claim approvals or rejections.
                </p>

              </div>

              {/* CLAIM REVIEW */}

              <div className="oc-section">

                <h3>Review Claim</h3>

                {["approved", "rejected"].includes(
                  selectedClaim.status
                ) ? (

                  <p className="oc-empty">
                    This claim has a final status and cannot
                    be reviewed again.
                  </p>

                ) : (

                  <form
                    className="oc-action-form"
                    onSubmit={submitReview}
                  >

                    <label htmlFor="review-status">
                      Update Claim Status
                    </label>

                    <select
                      id="review-status"
                      value={reviewStatus}
                      onChange={(event) =>
                        setReviewStatus(event.target.value)
                      }
                    >
                      {REVIEW_STATUSES.map((status) => (
                        <option
                          key={status.value}
                          value={status.value}
                        >
                          {status.label}
                        </option>
                      ))}
                    </select>

                    <label htmlFor="review-remarks">
                      Review Remarks
                    </label>

                    <textarea
                      id="review-remarks"
                      value={reviewRemarks}
                      placeholder="Enter your review remarks"
                      onChange={(event) =>
                        setReviewRemarks(event.target.value)
                      }
                    />

                    <button
                      type="submit"
                      className="oc-primary-button"
                      disabled={actionLoading}
                    >
                      {actionLoading
                        ? "Updating..."
                        : "Submit Review"}
                    </button>

                  </form>

                )}

              </div>

            </>

          )}

        </section>

      </div>

      </div>
    </DashboardLayout>
  );
}




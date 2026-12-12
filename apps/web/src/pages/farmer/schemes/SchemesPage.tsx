import { useEffect, useMemo, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  FileText,
  RotateCcw,
  Search,
  Sparkles,
} from "lucide-react";
import DashboardLayout from "../../../components/DashboardLayout";
import { useAuth } from "../../../context/useAuth";
import { API_BASE_URL } from "../../../services/api";
import { useLanguage } from "../../../i18n";
import "./Schemes.css";

type SchemeCategory =
  | "All"
  | "Insurance"
  | "Income & Credit"
  | "Irrigation & Input";

type AgriScheme = {
  id: string;
  name: string;
  category: Exclude<SchemeCategory, "All">;
  level: "Central" | "Karnataka State";
  matched: boolean;
  matchReason: string;
  summary: string;
  benefit: string;
  eligibility: string[];
  documents: string[];
  portalUrl: string;
  portalLabel: string;
};

type ProfileSummary = {
  state: string;
  district?: string | null;
  farmerType?: string | null;
  totalLandAcres: number;
  landCount: number;
  cropCount: number;
  crops: string[];
};

const FALLBACK_SCHEMES: AgriScheme[] = [
  {
    id: "pmfby",
    name: "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
    category: "Insurance",
    level: "Central",
    matched: true,
    matchReason: "Open to notified crop cultivators & sharecroppers",
    summary:
      "Crop insurance protection against non-preventable natural risks such as drought, dry spells, floods, inundation, pests/diseases, and post-harvest losses.",
    benefit:
      "Low farmer premium cap (2% for Kharif, 1.5% for Rabi, 5% for commercial/horticultural crops) with actuarial premium subsidy.",
    eligibility: [
      "Farmers (including sharecroppers and tenant farmers) growing notified crops in notified areas.",
      "Land ownership or valid tenancy/cultivation records for the insured plot.",
      "Enrollment completed before the seasonal cut-off deadline.",
    ],
    documents: [
      "Land record (RTC / Pahani) or tenancy/sowing certificate",
      "Aadhaar / identity proof & bank account passbook",
      "Sowing declaration / crop details",
    ],
    portalUrl: "https://pmfby.gov.in/",
    portalLabel: "Official PMFBY Portal",
  },
  {
    id: "pm-kisan",
    name: "PM-KISAN (Pradhan Mantri Kisan Samman Nidhi)",
    category: "Income & Credit",
    level: "Central",
    matched: true,
    matchReason: "Applies to cultivable landholding farmer families",
    summary:
      "Direct income support transferred to eligible landholding farmer families to assist with recurring crop and cultivation expenses.",
    benefit:
      "₹6,000 per year in three equal installments of ₹2,000 directly into Aadhaar-seeded bank accounts.",
    eligibility: [
      "Cultivable landholding recorded in the family's name as per state land records.",
      "Active bank account linked with Aadhaar and completed e-KYC.",
      "Excludes statutory exclusion categories defined under scheme guidelines.",
    ],
    documents: [
      "Aadhaar number & e-KYC verification",
      "Land ownership records (RTC / Pahani)",
      "Active bank account details",
    ],
    portalUrl: "https://pmkisan.gov.in/",
    portalLabel: "Official PM-KISAN Portal",
  },
  {
    id: "kcc",
    name: "Kisan Credit Card (KCC) & Interest Subvention",
    category: "Income & Credit",
    level: "Central",
    matched: true,
    matchReason: "Covers seasonal working-capital credit needs",
    summary:
      "Flexible working-capital credit line for seasonal crop production, post-harvest needs, and allied agricultural/animal husbandry activities.",
    benefit:
      "Timely short-term agricultural credit at concessional interest rates subject to timely repayment and scheme norms.",
    eligibility: [
      "Owner cultivators, tenant farmers, oral lessees, and sharecroppers.",
      "Self-Help Groups (SHGs) or Joint Liability Groups (JLGs) of farmers.",
    ],
    documents: [
      "Identity and address proof",
      "Landholding / cultivation proof & cropping pattern",
      "Passport-size photograph & bank KYC",
    ],
    portalUrl: "https://www.myscheme.gov.in/",
    portalLabel: "Browse on myScheme",
  },
  {
    id: "pmksy-pdmc",
    name: "PMKSY – Per Drop More Crop (Micro-Irrigation)",
    category: "Irrigation & Input",
    level: "Karnataka State",
    matched: true,
    matchReason: "Aligned with Karnataka micro-irrigation support",
    summary:
      "Supports drip and sprinkler irrigation systems to improve water-use efficiency and reduce pumping/input costs per hectare.",
    benefit:
      "Subsidy assistance on eligible drip/sprinkler kits as per state/central horticulture & agriculture guidelines.",
    eligibility: [
      "Farmers with assured water source/irrigation availability on the farm parcel.",
      "Valid land records and active registration on state agriculture/horticulture portals.",
    ],
    documents: [
      "RTC / Pahani land record",
      "Water source / borewell or irrigation details",
      "Bank & ID details + quotation/vendor norms",
    ],
    portalUrl: "https://raitamitra.karnataka.gov.in/",
    portalLabel: "Raitha Mitra (Karnataka)",
  },
];

const CATEGORIES: SchemeCategory[] = [
  "All",
  "Insurance",
  "Income & Credit",
  "Irrigation & Input",
];

export default function SchemesPage() {
  const { t } = useLanguage();
  const { user, token } = useAuth();
  const [selectedCategory, setSelectedCategory] = useState<SchemeCategory>("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [onlyMatched, setOnlyMatched] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(FALLBACK_SCHEMES[0].id);

  const [schemes, setSchemes] = useState<AgriScheme[]>(FALLBACK_SCHEMES);
  const [profileSummary, setProfileSummary] = useState<ProfileSummary | null>(null);
  const [loadedForToken, setLoadedForToken] = useState<string | null>(null);

  const loading = Boolean(token) && loadedForToken !== token;

  useEffect(() => {
    let active = true;
    const apiBase = API_BASE_URL;

    if (!token) return;

    fetch(`${apiBase}/api/v1/schemes/recommended`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!active || !data) return;
        if (Array.isArray(data.schemes) && data.schemes.length > 0) {
          setSchemes(data.schemes);
        }
        if (data.profileSummary) {
          setProfileSummary(data.profileSummary);
        }
      })
      .catch(() => {
        // Retain fallback list if backend is unreachable
      })
      .finally(() => {
        if (active) setLoadedForToken(token);
      });

    return () => {
      active = false;
    };
  }, [token]);

  const filteredSchemes = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return schemes.filter((s) => {
      const matchesCat =
        selectedCategory === "All" || s.category === selectedCategory;
      const matchesProfile = !onlyMatched || s.matched;
      const matchesQuery =
        !q ||
        s.name.toLowerCase().includes(q) ||
        s.summary.toLowerCase().includes(q) ||
        s.category.toLowerCase().includes(q) ||
        s.level.toLowerCase().includes(q) ||
        s.matchReason.toLowerCase().includes(q);
      return matchesCat && matchesProfile && matchesQuery;
    });
  }, [onlyMatched, schemes, searchQuery, selectedCategory]);

  const handleReset = () => {
    setSelectedCategory("All");
    setSearchQuery("");
    setOnlyMatched(false);
  };

  return (
    <DashboardLayout
      role="farmer"
      title={t("schemes")}
      subtitle={t("schemesAvailable")}
    >
      <div className="schemes-stack">
        <div role="status" className="schemes-notice">
          <strong>Profile Context ({user?.full_name || "Farmer"}):</strong>{" "}
          {profileSummary
            ? `${profileSummary.district ? `${profileSummary.district}, ` : ""}${profileSummary.state} · ${profileSummary.totalLandAcres} acres (${profileSummary.landCount} parcel${profileSummary.landCount === 1 ? "" : "s"}, ${profileSummary.cropCount} crop${profileSummary.cropCount === 1 ? "" : "s"})`
            : "Karnataka · Sign in with an active farmer profile to evaluate saved land and crop records."}{" "}
          {loading ? "(Refreshing profile matches...)" : ""}
        </div>

        <section className="schemes-panel schemes-toolbar">
          <div className="schemes-tabs" role="tablist" aria-label="Scheme categories">
            {CATEGORIES.map((cat) => (
              <button
                key={cat}
                type="button"
                role="tab"
                aria-selected={selectedCategory === cat}
                className={`schemes-tab ${selectedCategory === cat ? "active" : ""}`}
                onClick={() => setSelectedCategory(cat)}
              >
                {cat}
              </button>
            ))}
          </div>

          <div className="schemes-search-row">
            <div className="schemes-search-wrap">
              <Search size={16} className="schemes-search-icon" />
              <input
                type="text"
                className="schemes-search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search PMFBY, PM-KISAN, drip irrigation..."
                aria-label="Search schemes"
              />
            </div>

            <button
              type="button"
              className={`schemes-tab ${onlyMatched ? "active" : ""}`}
              onClick={() => setOnlyMatched((prev) => !prev)}
            >
              <Sparkles size={14} style={{ marginRight: 5, verticalAlign: "-2px" }} />
              {onlyMatched ? "Showing Profile Matches" : "Filter Profile Matches"}
            </button>

            <button
              type="button"
              className="schemes-reset-btn"
              onClick={handleReset}
            >
              <RotateCcw size={15} />
              <span>Reset</span>
            </button>
          </div>
        </section>

        {filteredSchemes.length === 0 ? (
          <section className="schemes-panel">
            <p className="schemes-empty">
              No schemes match your filter. Reset filters or search another keyword.
            </p>
          </section>
        ) : (
          <div className="schemes-list">
            {filteredSchemes.map((scheme) => {
              const isOpen = expandedId === scheme.id;
              return (
                <article className="schemes-card" key={scheme.id}>
                  <div className="schemes-card-top">
                    <div>
                      <div className="schemes-badges">
                        <span className="schemes-badge">{scheme.category}</span>
                        <span className="schemes-badge subtle">{scheme.level}</span>
                        {scheme.matched && (
                          <span className="schemes-badge">Matched to Profile</span>
                        )}
                      </div>
                      <h3>{scheme.name}</h3>
                    </div>

                    <button
                      type="button"
                      className="schemes-toggle-btn"
                      onClick={() =>
                        setExpandedId(isOpen ? null : scheme.id)
                      }
                    >
                      {isOpen ? "Hide Checklist" : "View Checklist"}
                    </button>
                  </div>

                  <div className="schemes-benefit">
                    <strong>Profile Assessment:</strong> {scheme.matchReason}
                  </div>

                  <p className="schemes-summary">{scheme.summary}</p>

                  <div className="schemes-benefit">
                    <strong>Key Benefit:</strong> {scheme.benefit}
                  </div>

                  {isOpen && (
                    <div className="schemes-details">
                      <div className="schemes-col">
                        <h4>
                          <CheckCircle2 size={16} />
                          <span>Eligibility Criteria</span>
                        </h4>
                        <ul>
                          {scheme.eligibility.map((item) => (
                            <li key={item}>{item}</li>
                          ))}
                        </ul>
                      </div>

                      <div className="schemes-col">
                        <h4>
                          <FileText size={16} />
                          <span>Documents Typically Required</span>
                        </h4>
                        <ul>
                          {scheme.documents.map((doc) => (
                            <li key={doc}>{doc}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  )}

                  <div className="schemes-card-footer">
                    <a
                      href={scheme.portalUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="schemes-link"
                    >
                      <span>{scheme.portalLabel}</span>
                      <ExternalLink size={14} />
                    </a>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>
    </DashboardLayout>
  );
}

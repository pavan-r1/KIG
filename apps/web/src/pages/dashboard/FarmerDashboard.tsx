import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, ChartNoAxesCombined, ChevronRight, CloudSun, FileCheck2, FileText, MapPin, ShieldCheck, Sprout, UserRound, Wheat } from "lucide-react";
import { useAuth } from "../../context/useAuth";
import { apiRequest } from "../../services/api";
import { languages, useLanguage } from "../../i18n";
import WeatherCard from "../../components/WeatherCard";
import BrandLogo from "../../components/BrandLogo";
import FarmerVerificationCard from "../../components/FarmerVerificationCard";
import "./FarmerDashboard.css";

type Profile = { id: number; village?: string | null; district?: string | null; state?: string; total_land_acres?: number | string | null };
type Land = { id: number; area_acres: number; village: string; district: string; state: string };
type Crop = { id: number; crop_name: string; cultivated_area_acres: number; status: string };
type Claim = { id: number; claim_number: string; crop_id: number; incident_type: string; status: string; submitted_at: string };
type SchemeResponse = { schemes: { id: string; name: string; matched: boolean }[] };
type Price = { commodity_name: string; market_name: string; district: string; modal_price: number; price_unit: string; price_date: string; source: string };

const localeLanguage: Record<string, string> = { en: "en-IN", kn: "kn-IN", hi: "hi-IN", te: "te-IN", ta: "ta-IN", ml: "ml-IN", mr: "mr-IN", bn: "bn-IN", gu: "gu-IN", pa: "pa-IN", or: "or-IN", ur: "ur-IN" };
function currentSeason() {
  const month = new Date().getMonth();
  const year = new Date().getFullYear();
  return month >= 5 && month <= 9 ? `Kharif ${year}` : month >= 10 ? `Rabi ${year}-${year + 1}` : `Rabi ${year}`;
}

export default function FarmerDashboard() {
  const navigate = useNavigate();
  const { user, token, logout } = useAuth();
  const { language, setLanguage, t } = useLanguage();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [lands, setLands] = useState<Land[]>([]);
  const [crops, setCrops] = useState<Crop[]>([]);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [schemeCount, setSchemeCount] = useState<number | null>(null);
  const [price, setPrice] = useState<Price | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  useEffect(() => {
    if (!token) return;
    let active = true;
    const headers = { Authorization: `Bearer ${token}` };
    void Promise.allSettled([
      apiRequest<Profile>("/api/v1/farmer/profile", { headers }),
      apiRequest<Land[]>("/api/v1/farmer/lands", { headers }),
      apiRequest<Crop[]>("/api/v1/farmer/crops", { headers }),
      apiRequest<Claim[]>("/api/v1/insurance/claims", { headers }),
      apiRequest<SchemeResponse>("/api/v1/schemes/recommended", { headers }),
    ]).then(async ([p, l, c, cl, sc]) => {
      if (!active) return;
      if (p.status === "fulfilled") setProfile(p.value);
      if (l.status === "fulfilled") setLands(l.value);
      if (c.status === "fulfilled") setCrops(c.value);
      if (cl.status === "fulfilled") setClaims(cl.value);
      if (sc.status === "fulfilled") setSchemeCount(sc.value.schemes.filter((item) => item.matched).length);
      if ([p, l, c, cl, sc].every((item) => item.status === "rejected")) setLoadError("KIG services are temporarily unavailable. Refresh to try again.");
      const district = p.status === "fulfilled" ? p.value.district : undefined;
      const state = p.status === "fulfilled" ? p.value.state : undefined;
      const params = new URLSearchParams();
      if (district) params.set("district", district);
      else if (state) params.set("state", state);
      try {
        const prices = await apiRequest<Price[]>(`/api/v1/market-price-search?${params.toString()}`);
        if (active && prices.length) setPrice(prices[0]);
      } catch { /* market service can be unavailable independently */ }
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [token]);

  const underReview = useMemo(() => claims.filter((claim) => ["submitted", "under_review", "more_information_required"].includes(claim.status)).length, [claims]);
  const approved = useMemo(() => claims.filter((claim) => claim.status === "approved").length, [claims]);
  const area = lands.reduce((sum, land) => sum + Number(land.area_acres || 0), 0);
  const location = [profile?.village, profile?.district, profile?.state].filter(Boolean).join(", ");
  const cropMap = new Map(crops.map((crop) => [crop.id, crop.crop_name]));
  const fmtDate = (date: string) => new Date(date).toLocaleDateString(localeLanguage[language] || "en-IN", { day: "numeric", month: "short", year: "numeric" });

  const serviceCards = [
    { title: t("insurance"), description: t("claimsIntro"), icon: ShieldCheck, path: "/farmer/insurance" },
    { title: t("mandi"), description: "Compare available commodity prices and trends.", icon: ChartNoAxesCombined, path: "/farmer/mandi" },
    { title: t("schemes"), description: "Review schemes matched to the details in your profile.", icon: FileText, path: "/farmer/schemes" },
    { title: t("weather"), description: "See local conditions and a short rain outlook.", icon: CloudSun, path: "#local-weather" },
    { title: t("profile"), description: "Review your farmer, land and crop information.", icon: UserRound, path: "/farmer/profile" },
    { title: t("myClaims"), description: "Track progress and officer updates on submitted claims.", icon: FileCheck2, path: "/farmer/insurance#my-claims" },
  ];

  return <div className="farmer-dashboard">
    <aside className="fd-sidebar">
      <Link to="/farmer/dashboard" className="fd-brand"><span><BrandLogo size={30} /></span><div><strong>KIG</strong><small>Krishi Intelligence Grid</small></div></Link>
      <span className="fd-nav-label">{t("services")}</span>
      <nav className="fd-nav">
        {([[t("dashboard"), "/farmer/dashboard", Sprout], [t("insurance"), "/farmer/insurance", ShieldCheck], [t("mandi"), "/farmer/mandi", ChartNoAxesCombined], [t("schemes"), "/farmer/schemes", FileText], [t("profile"), "/farmer/profile", UserRound]] as const).map(([label, path, Icon]) => <Link key={path} to={path} className={path.endsWith("dashboard") ? "active" : ""}><Icon size={19} />{label}</Link>)}
      </nav>
      <button className="fd-logout" onClick={() => { logout(); navigate("/"); }}><span>↗</span>{t("logout")}</button>
    </aside>
    <main className="fd-main">
      <header className="fd-header">
        <div><small>KRISHI INTELLIGENCE GRID</small><h1>{t("dashboard")}</h1></div>
        <div className="fd-header-actions">
          <label className="sr-only" htmlFor="fd-language">Language</label>
          <select id="fd-language" value={language} onChange={(e) => setLanguage(e.target.value as typeof language)}>{languages.map(([code, label]) => <option key={code} value={code}>{label}</option>)}</select>
          <span className="fd-verified"><ShieldCheck size={16} />{user?.is_verified ? t("verified") : t("pending")}</span>
          <button type="button" className="fd-notice" aria-label="Notifications" onClick={() => navigate("/farmer/insurance#my-claims")}><Bell size={19} />{underReview > 0 && <i>{underReview}</i>}</button>
          <Link to="/farmer/profile" className="fd-profile-pill"><span className="fd-avatar">{user?.full_name?.slice(0, 1).toUpperCase() || "F"}</span><span><strong>{user?.full_name || "Farmer"}</strong><small>{t("profile")}</small></span><ChevronRight size={16} /></Link>
        </div>
      </header>

      <section className="fd-hero"><div><span>{t("home")} · KIG</span><h2>{language === "kn" ? `ನಮಸ್ಕಾರ, ${user?.full_name || "ರೈತರೆ"}!` : language === "hi" ? `नमस्कार, ${user?.full_name || "किसान"}!` : `Namaste, ${user?.full_name || "Farmer"}!`}</h2><p>{t("welcome")}</p><div className="fd-hero-location"><MapPin size={15} />{location || t("noProfile")}</div></div><div className="fd-hero-art"><Wheat size={68} /><span>ಕೃಷಿ · KIG</span></div></section>

      <FarmerVerificationCard />

      {loadError && <div className="fd-error" role="alert">{loadError}<button onClick={() => window.location.reload()}>{t("open")}</button></div>}
      {loading ? <div className="fd-loading" aria-live="polite">{t("loading")}</div> : <>
        <section className="fd-overview">
          <div className="fd-section-title"><div><small>KIG</small><h2>{t("overview")}</h2></div><span>{t("currentSeason")}: {currentSeason()}</span></div>
          <div className="fd-stat-grid">
            <article><span className="fd-stat-icon green"><FileCheck2 size={19} /></span><small>{t("claims")}</small><strong>{claims.length}</strong><span>{t("myClaims")}</span></article>
            <article><span className="fd-stat-icon gold"><Bell size={19} /></span><small>{t("underReview")}</small><strong>{underReview}</strong><span>{t("claimsIntro")}</span></article>
            <article><span className="fd-stat-icon blue"><ShieldCheck size={19} /></span><small>{t("approved")}</small><strong>{approved}</strong><span>{t("verification")}</span></article>
            <article><span className="fd-stat-icon leaf"><FileText size={19} /></span><small>{t("schemesAvailable")}</small><strong>{schemeCount ?? "—"}</strong><span>{t("schemes")}</span></article>
          </div>
        </section>

        <div className="fd-content-grid">
          <section className="fd-panel fd-farmer-info"><div className="fd-panel-heading"><div><small>{t("farmerId")}: {profile?.id ?? "—"}</small><h2>{t("profile")}</h2></div><Link to="/farmer/profile">{t("open")} <ChevronRight size={16} /></Link></div>
            {!location && !lands.length && !crops.length ? <div className="fd-onboard"><p>{t("noProfile")}</p><Link to="/farmer/profile">{t("profile")} <ChevronRight size={15} /></Link></div> : <div className="fd-facts">
              <div><small>{t("village")}</small><strong>{profile?.village || lands[0]?.village || "—"}</strong></div><div><small>{t("district")}</small><strong>{profile?.district || lands[0]?.district || "—"}</strong></div><div><small>{t("state")}</small><strong>{profile?.state || lands[0]?.state || "—"}</strong></div><div><small>{t("land")}</small><strong>{area ? `${area.toFixed(2)} acres` : "—"}</strong></div><div className="fd-fact-wide"><small>{t("crops")}</small><strong>{crops.length ? crops.map((crop) => crop.crop_name).filter((name, i, a) => a.indexOf(name) === i).join(", ") : "—"}</strong></div>
            </div>}
          </section>
          <section className="fd-panel fd-market"><div className="fd-panel-heading"><div><small>{t("marketInfo")}</small><h2><ChartNoAxesCombined size={20} />{t("mandi")}</h2></div><Link to="/farmer/mandi">{t("open")} <ChevronRight size={16} /></Link></div>
            {price ? <><div className="fd-price"><strong>₹{Number(price.modal_price).toLocaleString(localeLanguage[language] || "en-IN")}</strong><span>/{price.price_unit}</span></div><p>{price.commodity_name} · {price.market_name}, {price.district}</p><small>{t("marketInfo")}: {fmtDate(price.price_date)} · {price.source}</small></> : <div className="fd-onboard"><p>No market records are available for your profile location yet. Browse all available markets.</p><Link to="/farmer/mandi">{t("mandi")} <ChevronRight size={15} /></Link></div>}
          </section>
        </div>

        <WeatherCard />

        <section className="fd-section" id="farmer-services"><div className="fd-section-title"><div><small>KIG SERVICES</small><h2>{t("services")}</h2></div></div><div className="fd-service-grid">{serviceCards.map(({ title, description, icon: Icon, path }) => <button key={title} className="fd-service" onClick={() => path === "#local-weather" ? document.getElementById("local-weather")?.scrollIntoView({ behavior: "smooth" }) : navigate(path)}><span><Icon size={21} /></span><strong>{title}</strong><p>{description}</p><i><ChevronRight size={17} /></i></button>)}</div></section>

        <div className="fd-content-grid fd-bottom-grid">
          <section className="fd-panel"><div className="fd-panel-heading"><div><small>KIG</small><h2>{t("recentActivity")}</h2></div><Link to="/farmer/insurance#my-claims">{t("myClaims")} <ChevronRight size={16} /></Link></div>{claims.length ? <div className="fd-activity-list">{claims.slice(0, 4).map((claim) => <Link key={claim.id} to="/farmer/insurance#my-claims"><span className="fd-activity-icon"><ShieldCheck size={17} /></span><span><strong>{claim.claim_number}</strong><small>{cropMap.get(claim.crop_id) || claim.incident_type} · {fmtDate(claim.submitted_at)}</small></span><em className={`status-${claim.status}`}>{claim.status.replaceAll("_", " ")}</em></Link>)}</div> : <div className="fd-onboard"><p>{t("noClaims")}</p><Link to="/farmer/insurance">{t("submitClaim")} <ChevronRight size={15} /></Link></div>}</section>
          <section className="fd-panel fd-season"><small>{t("currentSeason")}</small><strong>{currentSeason()}</strong><p>{crops.length ? `${crops.length} ${t("crops").toLowerCase()} · ${area.toFixed(2)} acres` : t("noProfile")}</p><Link to="/farmer/profile">{t("profile")} <ChevronRight size={16} /></Link></section>
        </div>
      </>}
      <footer className="fd-footer">© 2026 KIG · {t("welcome")}</footer>
    </main>
  </div>;
}

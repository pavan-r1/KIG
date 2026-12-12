import { useState, type ReactNode } from "react";
import {
  ArrowRight,
  Sprout,
  ShieldCheck,
  ChartNoAxesCombined,
  FileText,
  Menu,
  X,
  Leaf,
  Wheat,
  CloudSun,
  Mic,
  Languages,
  Users,
  Tractor,
  CheckCircle2,
  HandHeart,
} from "lucide-react";

import {
  Routes,
  Route,
  Navigate,
  useNavigate,
} from "react-router-dom";

import LoginPage from "./pages/auth/LoginPage";
import RegisterPage from "./pages/auth/RegisterPage";
import DashboardPage from "./pages/dashboard/DashboardPage";

import CropInsurancePage from "./pages/farmer/CropInsurancePage";
import MandiForecastPage from "./pages/farmer/mandi/MandiForecastPage";
import SchemesPage from "./pages/farmer/schemes/SchemesPage";
import FarmerProfilePage from "./pages/farmer/FarmerProfilePage";
import ChatbotWidget from "./components/ChatbotWidget";
import BrandLogo from "./components/BrandLogo";

import OfficerClaimsPage from "./pages/officer/OfficerClaimsPage";
import FarmerRecordsPage from "./pages/officer/records/FarmerRecordsPage";
import ClaimReportsPage from "./pages/officer/reports/ClaimReportsPage";
import AdminLoginPage from "./pages/auth/AdminLoginPage";
import AdminDashboardPage from "./pages/admin/AdminDashboardPage";
import FarmerVerificationPage from "./pages/officer/verification/FarmerVerificationPage";

import { useAuth } from "./context/useAuth";
import { apiRequest } from "./services/api";

import "./App.css";

// ==========================================
// TOMATO PRICE FORECAST
// ==========================================

type PredictionResult = {
  success: boolean;
  commodity: string;
  market_id: number;
  market_name: string;
  district: string;
  state: string;
  latest_price_date: string;
  prediction_date: string;
  predicted_modal_price: number;
  price_unit: string;
  model: string;
  note: string;
};

const forecastMarkets = [
  { id: 5, name: "Ramanagara APMC" },
  { id: 9, name: "Bangarpet APMC" },
  { id: 12, name: "Gundlupet APMC" },
  { id: 7, name: "Ranebennur APMC" },
  { id: 17, name: "Binny Mill APMC" },
  { id: 15, name: "Bagepalli APMC" },
  { id: 10, name: "Kadur APMC" },
  { id: 11, name: "Shimoga APMC" },
  { id: 22, name: "Chintamani APMC" },
  { id: 16, name: "Doddaballapur APMC" },
  { id: 4, name: "Chamarajanagar APMC" },
  { id: 6, name: "Channapatna APMC" },
  { id: 18, name: "Mysuru APMC" },
  { id: 8, name: "Gauribidanur APMC" },
];

function PriceForecast() {
  const [marketId, setMarketId] = useState("5");
  const [result, setResult] = useState<PredictionResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function getPrediction() {
    setLoading(true);
    setError("");
    setResult(null);

    try {
      const data = await apiRequest<PredictionResult>(
        `/api/v1/price-prediction/tomato?market_id=${marketId}`
      );
      setResult(data);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to connect to the forecasting service."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="forecast-section" id="forecast">
      <div className="forecast-container">
        {/* FORECAST INTRODUCTION */}
        <div className="forecast-copy">
          <span className="eyebrow">AI-POWERED MARKET INTELLIGENCE</span>

          <h2>Know your market before you sell.</h2>

          <p>
            Explore an AI-based Tomato price estimate using historical mandi
            price records to help farmers make more informed selling decisions.
          </p>
        </div>

        {/* FORECAST CARD */}
        <div className="forecast-card">
          <div className="forecast-card-header">
            <div className="forecast-icon">
              <ChartNoAxesCombined size={26} />
            </div>

            <div>
              <h3>Tomato Price Forecast</h3>
              <p>Karnataka mandi market</p>
            </div>
          </div>

          <label htmlFor="forecast-market">Select your mandi</label>

          <select
            id="forecast-market"
            value={marketId}
            onChange={(e) => {
              setMarketId(e.target.value);
              setResult(null);
              setError("");
            }}
          >
            {forecastMarkets.map((market) => (
              <option key={market.id} value={market.id}>
                {market.name}
              </option>
            ))}
          </select>

          <button
            className="forecast-button"
            onClick={getPrediction}
            disabled={loading}
          >
            {loading
              ? "Analysing market data..."
              : "Predict Tomato Price"}

            {!loading && <ArrowRight size={17} />}
          </button>

          {/* ERROR */}
          {error && <div className="forecast-error">{error}</div>}

          {/* PREDICTION RESULT */}
          {result && (
            <div className="forecast-result">
              <span className="forecast-result-label">
                Predicted Modal Price
              </span>

              <div className="forecast-price">
                ₹
                {result.predicted_modal_price.toLocaleString("en-IN", {
                  maximumFractionDigits: 2,
                })}
              </div>

              <span className="forecast-unit">{result.price_unit}</span>

              <div className="forecast-details">
                <div>
                  <span>Market</span>
                  <strong>{result.market_name}</strong>
                </div>

                <div>
                  <span>District</span>
                  <strong>{result.district}</strong>
                </div>

                <div>
                  <span>Latest data</span>
                  <strong>{result.latest_price_date}</strong>
                </div>

                <div>
                  <span>Forecast date</span>
                  <strong>{result.prediction_date}</strong>
                </div>
              </div>

              <p className="forecast-note">{result.note}</p>

              <p className="forecast-disclaimer">
                This is an experimental AI prediction, not a guaranteed market
                price.
              </p>
            </div>
          )}

          {/* DEFAULT MESSAGE */}
          {!result && !error && (
            <p className="forecast-hint">
              Select a market and request an AI-based price estimate.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}

// ==========================================
// HOME PAGE
// ==========================================

function HomePage() {
  const navigate = useNavigate();

  const [menuOpen, setMenuOpen] = useState(false);
  const [showRoles, setShowRoles] = useState(false);

  const features = [
    {
      icon: ShieldCheck,
      title: "Crop Insurance Protection",
      description:
        "AI-assisted claim assessment, transparent verification and insurance claim tracking.",
      color: "green",
    },
    {
      icon: ChartNoAxesCombined,
      title: "Mandi Price Intelligence",
      description:
        "Compare agricultural market prices and discover better selling opportunities.",
      color: "gold",
    },
    {
      icon: FileText,
      title: "Government Scheme Finder",
      description:
        "Discover government schemes and find benefits that match your eligibility.",
      color: "orange",
    },
  ];

  const steps = [
    {
      number: "01",
      title: "Create your profile",
      description:
        "Register your details, land information and crop records.",
      icon: Users,
    },
    {
      number: "02",
      title: "Get intelligent guidance",
      description:
        "Use multilingual AI assistance and discover relevant services.",
      icon: Sprout,
    },
    {
      number: "03",
      title: "Make informed decisions",
      description:
        "Track claims, compare mandi prices and explore schemes.",
      icon: CheckCircle2,
    },
  ];

  return (
    <main>
      {/* NAVBAR */}
      <header className="navbar">
        <a className="brand" href="#home" aria-label="KIG home">
          <span className="brand-mark">
            <BrandLogo size={34} />
          </span>

          <span className="brand-copy">
            <strong>KIG</strong>
            <small>Krishi Intelligence Grid</small>
          </span>
        </a>

        <button
          className="mobile-menu"
          onClick={() => setMenuOpen(!menuOpen)}
          aria-label="Toggle navigation"
        >
          {menuOpen ? <X /> : <Menu />}
        </button>

        <nav className={menuOpen ? "nav-links open" : "nav-links"}>
          <a href="#home" onClick={() => setMenuOpen(false)}>
            Home
          </a>

          <a href="#features" onClick={() => setMenuOpen(false)}>
            Features
          </a>

          <a href="#forecast" onClick={() => setMenuOpen(false)}>
            Price Forecast
          </a>

          <a href="#how-it-works" onClick={() => setMenuOpen(false)}>
            How it works
          </a>

          <a href="#impact" onClick={() => setMenuOpen(false)}>
            Impact
          </a>

          <a href="#contact" onClick={() => setMenuOpen(false)}>
            Contact
          </a>

          <button className="nav-login" onClick={() => setShowRoles(true)}>
            Login <ArrowRight size={16} />
          </button>
        </nav>
      </header>

      {/* HERO SECTION */}
      <section className="hero" id="home">
        <div className="hero-overlay" />

        <div className="hero-content">
          <span className="eyebrow">
            <Leaf size={15} />
            SMARTER AGRICULTURE. STRONGER FUTURES.
          </span>

          <h1>
            Empowering
            <br />
            Every Farmer,
            <br />
            Protecting
            <br />
            Every Harvest.
          </h1>

          <p>
            Bringing intelligent agricultural services together to support
            farmers with insurance, market insights and government schemes.
          </p>

          <button
            className="primary-button"
            onClick={() => setShowRoles(true)}
          >
            Get Started <ArrowRight size={17} />
          </button>

          <div className="hero-note">
            <span className="note-line" />
            Data today. Stronger farmers tomorrow.
          </div>
        </div>

        <div className="hero-bottom">
          <span>
            <Sprout size={16} />
            Agriculture-first intelligence
          </span>

          <span>
            <Languages size={16} />
            Multilingual access
          </span>

          <span>
            <ShieldCheck size={16} />
            Transparent assistance
          </span>
        </div>
      </section>

      {/* FEATURES */}
      <section className="feature-section section-wrap" id="features">
        <div className="section-heading">
          <span className="eyebrow">WHAT KIG OFFERS</span>

          <h2>One platform. Many possibilities.</h2>

          <p>
            Essential agricultural services, connected through one
            farmer-friendly platform.
          </p>
        </div>

        <div className="feature-grid">
          {features.map((feature) => {
            const Icon = feature.icon;

            return (
              <article className="feature-card" key={feature.title}>
                <div className={`feature-icon ${feature.color}`}>
                  <Icon size={27} />
                </div>

                <h3>{feature.title}</h3>

                <p>{feature.description}</p>

                <a href="#how-it-works" className="text-link">
                  Explore feature
                  <ArrowRight size={15} />
                </a>
              </article>
            );
          })}
        </div>
      </section>

      {/* TOMATO PRICE FORECAST */}
      <PriceForecast />

      {/* VOICE SECTION */}
      <section className="voice-section">
        <div className="voice-copy">
          <span className="eyebrow">BUILT FOR EVERY FARMER</span>

          <h2>Technology that speaks your language.</h2>

          <p>
            KIG is designed to make agricultural information easier to access.
            Our planned VoiceFirst experience will help farmers interact
            through their preferred Indian language.
          </p>

          <div className="voice-points">
            <span>
              <Mic size={18} />
              Voice-based interaction
            </span>

            <span>
              <Languages size={18} />
              Multilingual assistance
            </span>

            <span>
              <HandHeart size={18} />
              Farmer-friendly guidance
            </span>
          </div>

          <button
            className="primary-button"
            onClick={() => setShowRoles(true)}
          >
            Explore KIG <ArrowRight size={17} />
          </button>
        </div>

        <div className="voice-visual">
          <div className="voice-orbit orbit-one" />
          <div className="voice-orbit orbit-two" />

          <div className="voice-center">
            <Mic size={43} />
          </div>

          <div className="voice-tag tag-one">
            <Languages size={17} />
            Your language
          </div>

          <div className="voice-tag tag-two">
            <Sprout size={17} />
            Your farm
          </div>

          <div className="voice-tag tag-three">
            <Wheat size={17} />
            Your harvest
          </div>
        </div>
      </section>

      {/* HOW KIG WORKS */}
      <section className="steps-section section-wrap" id="how-it-works">
        <div className="section-heading">
          <span className="eyebrow">SIMPLE BY DESIGN</span>

          <h2>How KIG works</h2>

          <p>
            Access useful agricultural services in a few simple steps.
          </p>
        </div>

        <div className="steps-grid">
          {steps.map((step) => {
            const Icon = step.icon;

            return (
              <article className="step-card" key={step.number}>
                <span className="step-number">{step.number}</span>

                <div className="step-icon">
                  <Icon size={25} />
                </div>

                <h3>{step.title}</h3>

                <p>{step.description}</p>
              </article>
            );
          })}
        </div>
      </section>

      {/* IMPACT */}
      <section className="impact-section" id="impact">
        <div className="impact-inner">
          <div>
            <span className="eyebrow light">OUR PURPOSE</span>

            <h2>Building a stronger future for Indian agriculture.</h2>

            <p>
              KIG aims to make agricultural information, insurance assistance
              and government support more accessible, understandable and
              transparent.
            </p>

            <button
              className="light-button"
              onClick={() => setShowRoles(true)}
            >
              Join KIG <ArrowRight size={17} />
            </button>
          </div>

          <div className="impact-values">
            <div>
              <ShieldCheck />
              <strong>Trust</strong>
              <span>Transparent processes</span>
            </div>

            <div>
              <CloudSun />
              <strong>Intelligence</strong>
              <span>Useful farm insights</span>
            </div>

            <div>
              <HandHeart />
              <strong>Inclusion</strong>
              <span>Farmer-first access</span>
            </div>

            <div>
              <Tractor />
              <strong>Progress</strong>
              <span>Better decisions</span>
            </div>
          </div>
        </div>
      </section>

      {/* CONTACT */}
      <section className="contact-section section-wrap" id="contact">
        <div>
          <span className="eyebrow">LET'S GROW TOGETHER</span>

          <h2>A smarter tomorrow starts with the right information.</h2>

          <p>
            Explore KIG and discover a connected approach to agricultural
            support.
          </p>
        </div>

        <button className="primary-button" onClick={() => setShowRoles(true)}>
          Get Started <ArrowRight size={17} />
        </button>
      </section>

      {/* FOOTER */}
      <footer className="footer">
        <a className="brand footer-brand" href="#home">
          <span className="brand-mark">
            <BrandLogo size={30} />
          </span>

          <span className="brand-copy">
            <strong>KIG</strong>
            <small>Krishi Intelligence Grid</small>
          </span>
        </a>

        <p>Empowering every farmer, protecting every harvest.</p>

        <span className="copyright">© 2026 KIG. All rights reserved.</span>
      </footer>

      {/* ROLE SELECTION MODAL */}
      {showRoles && (
        <div
          className="modal-backdrop"
          onClick={() => setShowRoles(false)}
        >
          <section
            className="role-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="role-title"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              className="modal-close"
              onClick={() => setShowRoles(false)}
              aria-label="Close"
            >
              <X />
            </button>

            <span className="eyebrow">WELCOME TO KIG</span>

            <h2 id="role-title">How would you like to continue?</h2>

            <p>Choose your role to explore the platform.</p>

            <button
              className="role-option"
              onClick={() => navigate("/login/farmer")}
            >
              <span className="role-icon">
                <Sprout />
              </span>

              <span>
                <strong>I am a Farmer</strong>
                <small>Claims, crop information and schemes</small>
              </span>

              <ArrowRight />
            </button>

            <button
              className="role-option"
              onClick={() => navigate("/login/officer")}
            >
              <span className="role-icon officer">
                <ShieldCheck />
              </span>

              <span>
                <strong>I am an Insurance Officer</strong>
                <small>Review claims and verify evidence</small>
              </span>

              <ArrowRight />
            </button>
          </section>
        </div>
      )}
    </main>
  );
}

// ==========================================
// PROTECTED ROUTE
// ==========================================

function ProtectedRoute({
  allowedRole,
  children,
}: {
  allowedRole: "farmer" | "officer" | "admin";
  children: ReactNode;
}) {
  const { user, role, loading } = useAuth();

  if (loading) {
    return (
      <div style={{ padding: 40 }}>
        Loading your KIG account...
      </div>
    );
  }

  if (!user) {
    return <Navigate to={allowedRole === "admin" ? "/adminlogin" : `/login/${allowedRole}`} replace />;
  }

  if (role !== allowedRole) {
    return (
      <Navigate
        to={
          role === "admin"
            ? "/admindashboard"
            : role === "officer"
            ? "/officer/dashboard"
            : "/farmer/dashboard"
        }
        replace
      />
    );
  }

  return <>{children}</>;
}

// ==========================================
// MAIN APPLICATION ROUTES
// ==========================================

function App() {
  const { role } = useAuth();
  return (
    <>
    <Routes>
      {/* PUBLIC LANDING PAGE */}
      <Route path="/" element={<HomePage />} />

      {/* AUTHENTICATION */}
      <Route path="/login/:role" element={<LoginPage />} />
      <Route path="/adminlogin" element={<AdminLoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      {/* FARMER DASHBOARD & DETAIL PAGES */}
      <Route
        path="/farmer/dashboard"
        element={
          <ProtectedRoute allowedRole="farmer">
            <DashboardPage role="farmer" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/farmer/insurance"
        element={
          <ProtectedRoute allowedRole="farmer">
            <CropInsurancePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/farmer/mandi"
        element={
          <ProtectedRoute allowedRole="farmer">
            <MandiForecastPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/farmer/schemes"
        element={
          <ProtectedRoute allowedRole="farmer">
            <SchemesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/farmer/voice"
        element={<Navigate to="/farmer/dashboard" replace />}
      />
      <Route
        path="/farmer/profile"
        element={
          <ProtectedRoute allowedRole="farmer">
            <FarmerProfilePage />
          </ProtectedRoute>
        }
      />

      {/* OFFICER DASHBOARD & DETAIL PAGES */}
      <Route
        path="/officer/dashboard"
        element={
          <ProtectedRoute allowedRole="officer">
            <DashboardPage role="officer" />
          </ProtectedRoute>
        }
      />
      <Route
        path="/officer/claims"
        element={
          <ProtectedRoute allowedRole="officer">
            <OfficerClaimsPage />
          </ProtectedRoute>
        }
      />
      <Route path="/officer/claims/review" element={<Navigate to="/officer/claims" replace />} />
      <Route path="/officer/claims/verification" element={<Navigate to="/officer/claims" replace />} />
      <Route
        path="/officer/records"
        element={
          <ProtectedRoute allowedRole="officer">
            <FarmerRecordsPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/officer/farmers/verification"
        element={
          <ProtectedRoute allowedRole="officer">
            <FarmerVerificationPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/officer/reports"
        element={
          <ProtectedRoute allowedRole="officer">
            <ClaimReportsPage />
          </ProtectedRoute>
        }
      />

      <Route path="/admindashboard" element={<ProtectedRoute allowedRole="admin"><AdminDashboardPage /></ProtectedRoute>} />

      {/* UNKNOWN ROUTES */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
    {role === "farmer" && <ChatbotWidget />}
    </>
  );
}

export default App;


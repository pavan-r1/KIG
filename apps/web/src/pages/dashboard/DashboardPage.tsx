import { Link, useNavigate } from "react-router-dom";
import {
  Sprout,
  ShieldCheck,
  ChartNoAxesCombined,
  LogOut,
  User,
  LayoutDashboard,
  ClipboardCheck,
  Users,
  CloudSun,
  Droplets,
  RefreshCw,
  UserCheck,
} from "lucide-react";
import { useAuth } from "../../context/useAuth";
import { apiRequest } from "../../services/api";
import { useState } from "react";
import FarmerDashboard from "./FarmerDashboard";
import BrandLogo from "../../components/BrandLogo";
import "./Dashboard.css";

type DashboardPageProps = {
  role: "farmer" | "officer";
};

type WeatherData = {
  timezone: string;
  current: { temperature_2m: number; relative_humidity_2m: number; precipitation: number; weather_code: number; wind_speed_10m: number };
  daily: { time: string[]; precipitation_probability_max: number[]; temperature_2m_max: number[]; temperature_2m_min: number[] };
};

function weatherDescription(code: number) {
  if (code === 0) return "Clear";
  if (code <= 3) return "Partly cloudy";
  if ([45, 48].includes(code)) return "Fog";
  if (code >= 51 && code <= 67) return "Drizzle or rain";
  if (code >= 71 && code <= 77) return "Snow";
  if (code >= 80 && code <= 82) return "Rain showers";
  if (code >= 95) return "Thunderstorm";
  return "Cloudy";
}

export default function DashboardPage({
  role,
}: DashboardPageProps) {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const [weather, setWeather] = useState<WeatherData | null>(null);
  const [weatherError, setWeatherError] = useState("");
  const [weatherLoading, setWeatherLoading] = useState(false);

  const isFarmer = role === "farmer";

  function handleLogout() {
    logout();
    navigate("/");
  }

  function loadWeather() {
    if (!navigator.geolocation) {
      setWeatherError("Location is not available in this browser.");
      return;
    }
    setWeatherLoading(true);
    setWeatherError("");
    navigator.geolocation.getCurrentPosition(async ({ coords }) => {
      try {
        const result = await apiRequest<WeatherData>(`/api/v1/weather/current?latitude=${coords.latitude}&longitude=${coords.longitude}`);
        setWeather(result);
      } catch (err) {
        setWeatherError(err instanceof Error ? err.message : "Could not load weather.");
      } finally {
        setWeatherLoading(false);
      }
    }, (err) => {
      setWeatherLoading(false);
      setWeatherError(err.code === err.PERMISSION_DENIED ? "Allow location access to see local weather." : "Could not determine your location. Try again outdoors or enter location in device settings.");
    }, { enableHighAccuracy: false, timeout: 12000, maximumAge: 300000 });
  }

  if (isFarmer) return <FarmerDashboard />;

  const modules = [
    {
      icon: ClipboardCheck,
      title: "Claims Review & Verification",
      description: "Review farmer submissions, evidence, documents and risk assessments in one workspace.",
      path: "/officer/claims",
    },
    {
      icon: Users,
      title: "Farmer Records",
      description: "Access farmer and claim-related records.",
      path: "/officer/records",
    },
    {
      icon: UserCheck,
      title: "Farmer Verification",
      description: "Review farmer profile and location details, then verify accounts.",
      path: "/officer/farmers/verification",
    },
    {
      icon: ChartNoAxesCombined,
      title: "Reports",
      description: "View claim status, risk and verification reports.",
      path: "/officer/reports",
    },
  ];

  return (
    <div className="dashboard-page">
      <aside className="dashboard-sidebar">
        <div className="dashboard-brand">
          <BrandLogo size={36} />
          <div>
            <strong>KIG</strong>
            <span>Krishi Intelligence Grid</span>
          </div>
        </div>

        <div className="dashboard-nav-title">MENU</div>

        <nav className="dashboard-officer-nav">
          <Link className="dashboard-nav active" to="/officer/dashboard"><LayoutDashboard size={19} />Dashboard</Link>
          <Link className="dashboard-nav" to="/officer/claims"><ClipboardCheck size={19} />Claims Review &amp; Verification</Link>
          <Link className="dashboard-nav" to="/officer/records"><Users size={19} />Farmer Records</Link>
          <Link className="dashboard-nav" to="/officer/farmers/verification"><UserCheck size={19} />Farmer Verification</Link>
          <Link className="dashboard-nav" to="/officer/reports"><ChartNoAxesCombined size={19} />Reports</Link>
        </nav>

        <button
          className="dashboard-logout"
          onClick={handleLogout}
        >
          <LogOut size={19} />
          Logout
        </button>
      </aside>

      <main className="dashboard-main">
        <header className="dashboard-header">
          <div>
            <span className="dashboard-eyebrow">
              KRISHI INTELLIGENCE GRID
            </span>

            <h1>
              {isFarmer ? "Farmer Dashboard" : "Officer Dashboard"}
            </h1>
          </div>

          <div className="dashboard-user">
            <div className="dashboard-avatar">
              <User size={21} />
            </div>

            <div>
              <strong>{user?.full_name || "KIG User"}</strong>
              <span>
                {isFarmer ? "Farmer" : "Insurance Officer"}
              </span>
            </div>
          </div>
        </header>

        <section className="dashboard-welcome">
          <div>
            <span>WELCOME TO KIG</span>

            <h2>
              Hello, {user?.full_name || "User"}!
            </h2>

            <p>
              {isFarmer
                ? "Manage your agricultural services, explore market prices and access government support."
                : "Manage farmer insurance claims, verification activities and agricultural records."}
            </p>
          </div>

          {isFarmer ? (
            <Sprout size={65} />
          ) : (
            <ShieldCheck size={65} />
          )}
        </section>

        <section className="dashboard-section">
          {isFarmer && <article className="weather-card">
            <div className="weather-card-title"><span><CloudSun size={22} /> Local weather</span><button type="button" onClick={loadWeather} disabled={weatherLoading} aria-label="Load local weather"><RefreshCw size={16} /> {weatherLoading ? "Loading…" : weather ? "Refresh" : "Use my location"}</button></div>
            {weather ? <>
              <div className="weather-now"><strong>{Math.round(weather.current.temperature_2m)}°C</strong><span>{weatherDescription(weather.current.weather_code)} · {weather.timezone.replaceAll("_", " ")}</span></div>
              <div className="weather-meta"><span><Droplets size={16} /> Humidity {weather.current.relative_humidity_2m}%</span><span>Rain {weather.current.precipitation} mm</span><span>Wind {weather.current.wind_speed_10m} km/h</span></div>
              <div className="weather-days">{weather.daily.time.slice(0, 3).map((day, i) => <span key={day}>{new Date(`${day}T12:00:00`).toLocaleDateString(undefined, { weekday: "short" })}: {weather.daily.temperature_2m_min[i]}–{weather.daily.temperature_2m_max[i]}°C · {weather.daily.precipitation_probability_max[i]}% rain</span>)}</div>
              <small>Source: <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a>. Forecasts are estimates.</small>
            </> : <p>{weatherError || "Tap to request your location and view current conditions with a 3-day rain outlook."}</p>}
          </article>}
          <div className="dashboard-section-heading">
            <div>
              <span>YOUR WORKSPACE</span>
              <h2>
                {isFarmer
                  ? "Agricultural Services"
                  : "Officer Services"}
              </h2>
            </div>
          </div>

          <div className="dashboard-module-grid">
            {modules.map((module) => {
              const Icon = module.icon;

              return (
                <article
                  className="dashboard-module"
                  key={module.title}
                >
                  <div className="dashboard-module-icon">
                    <Icon size={25} />
                  </div>

                  <h3>{module.title}</h3>

                  <p>{module.description}</p>

                  <button
                    onClick={() => navigate(module.path)}
                    className="dashboard-module-link"
                  >
                    Explore <span>→</span>
                  </button>
                </article>
              );
            })}
          </div>
        </section>

        <footer className="dashboard-footer">
          © 2026 KIG – Krishi Intelligence Grid
        </footer>
      </main>
    </div>
  );
}


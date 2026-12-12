import type { ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard,
  ShieldCheck,
  ChartNoAxesCombined,
  FileText,
  ClipboardCheck,
  Users,
  LogOut,
  User,
  MapPinned,
  UserCheck,
} from "lucide-react";
import { useAuth } from "../context/useAuth";
import "../pages/dashboard/Dashboard.css";
import { languages, useLanguage } from "../i18n";
import BrandLogo from "./BrandLogo";

type DashboardLayoutProps = {
  role: "farmer" | "officer" | "admin";
  eyebrow?: string;
  title: string;
  subtitle?: string;
  children: ReactNode;
};

export default function DashboardLayout({
  role,
  eyebrow = "KRISHI INTELLIGENCE GRID",
  title,
  subtitle,
  children,
}: DashboardLayoutProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuth();
  const { language, setLanguage, t } = useLanguage();

  const isFarmer = role === "farmer";
  const isAdmin = role === "admin";

  function handleLogout() {
    logout();
    navigate("/");
  }

  const navItems = isFarmer
    ? [
        {
          label: t("dashboard"),
          path: "/farmer/dashboard",
          icon: LayoutDashboard,
        },
        {
          label: t("insurance"),
          path: "/farmer/insurance",
          icon: ShieldCheck,
        },
        {
          label: t("mandi"),
          path: "/farmer/mandi",
          icon: ChartNoAxesCombined,
        },
        {
          label: t("schemes"),
          path: "/farmer/schemes",
          icon: FileText,
        },
        {
          label: t("profile"),
          path: "/farmer/profile",
          icon: MapPinned,
        },
      ]
    : isAdmin
      ? [
          { label: "Administration", path: "/admindashboard", icon: LayoutDashboard },
          { label: "Add Officer", path: "/admindashboard#add-officer", icon: User },
          { label: "Pending Officers", path: "/admindashboard#pending-officers", icon: Users },
          { label: "Audit Logs", path: "/admindashboard#audit-logs", icon: ClipboardCheck },
        ]
      : [
        {
          label: "Dashboard",
          path: "/officer/dashboard",
          icon: LayoutDashboard,
        },
        {
          label: "Claims Review & Verification",
          path: "/officer/claims",
          icon: ClipboardCheck,
        },
        {
          label: "Farmer Records",
          path: "/officer/records",
          icon: Users,
        },
        {
          label: "Farmer Verification",
          path: "/officer/farmers/verification",
          icon: UserCheck,
        },
        {
          label: "Claim Reports",
          path: "/officer/reports",
          icon: ChartNoAxesCombined,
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

        <nav style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = item.path.includes("#")
              ? `${location.pathname}${location.hash}` === item.path
              : location.pathname === item.path && !location.hash;

            return (
              <Link
                key={item.path}
                to={item.path}
                className={`dashboard-nav ${active ? "active" : ""}`}
                style={{ textDecoration: "none" }}
              >
                <Icon size={19} />
                {item.label}
              </Link>
            );
          })}
        </nav>

        <button className="dashboard-logout" onClick={handleLogout}>
          <LogOut size={19} />
          Logout
        </button>
      </aside>

      <main className="dashboard-main">
        <header className="dashboard-header">
          <div>
            <span className="dashboard-eyebrow">{eyebrow}</span>
            <h1>{title}</h1>
            {subtitle && (
              <p style={{ margin: "6px 0 0", color: "#6c746b" }}>
                {subtitle}
              </p>
            )}
          </div>

          {isFarmer && <label className="layout-language"><span className="sr-only">Language</span><select aria-label="Interface language" value={language} onChange={(event) => setLanguage(event.target.value as typeof language)}>{languages.map(([code, name]) => <option value={code} key={code}>{name}</option>)}</select></label>}

          <div className="dashboard-user">
            <div className="dashboard-avatar">
              <User size={21} />
            </div>

            <div>
              <strong>{user?.full_name || "KIG User"}</strong>
            <span>{isFarmer ? "Farmer" : isAdmin ? "Administrator" : "Insurance Officer"}</span>
            </div>
          </div>
        </header>

        {children}

        <footer className="dashboard-footer">
          © 2026 KIG – Krishi Intelligence Grid
        </footer>
      </main>
    </div>
  );
}


import React, { useState, useEffect, createContext, useContext, Suspense } from "react";
import { Link, useLocation, useNavigate, Outlet } from "react-router-dom";
import {
  Home as HomeIcon,
  Map as MapIcon,
  History,
  CloudSun,
  Settings,
  LogOut,
  Calendar,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Wheat,
} from "lucide-react";
import ApiService from "../services/api";
import { clearAllAnalysisCache } from "../utils/analysisCache";
import AppErrorBoundary from "../components/AppErrorBoundary";
import LeafMark from "../components/LeafMark";

// Create context to share active Field ID across Dashboard / History
interface FieldContextType {
  activeFieldId: string | null;
  setActiveFieldId: React.Dispatch<React.SetStateAction<string | null>>;
  selectedFieldData: any | null;
  setSelectedFieldData: React.Dispatch<React.SetStateAction<any | null>>;
  areaUnit: "hectares" | "acres";
  setAreaUnit: (unit: "hectares" | "acres") => void;
  mapOverlayMode: "none" | "crop" | "moisture";
  setMapOverlayMode: (mode: "none" | "crop" | "moisture") => void;
  cropGrid: any | null;
  setCropGrid: (grid: any | null) => void;
  moistureGrid: any | null;
  setMoistureGrid: (grid: any | null) => void;
  user: { name: string; email: string } | null;
  currentSeason: string;
}

export const FieldContext = createContext<FieldContextType>({
  activeFieldId: null,
  setActiveFieldId: () => { },
  selectedFieldData: null,
  setSelectedFieldData: () => { },
  areaUnit: "hectares",
  setAreaUnit: () => { },
  mapOverlayMode: "none",
  setMapOverlayMode: () => { },
  cropGrid: null,
  setCropGrid: () => { },
  moistureGrid: null,
  setMoistureGrid: () => { },
  user: null,
  currentSeason: "",
});

export const useFieldContext = () => useContext(FieldContext);

const ANALYSIS_PATHS = ["/area-selection", "/crop-analysis", "/moisture-analysis"];

const PAGE_TITLES: Record<string, { section?: string; title: string }> = {
  "/home": { title: "Home" },
  "/area-selection": { section: "Field analysis", title: "Select area" },
  "/crop-analysis": { section: "Field analysis", title: "Crop and growth stage" },
  "/moisture-analysis": { section: "Field analysis", title: "Water stress and irrigation" },
  "/history": { title: "Field history" },
  "/weather": { title: "Weather" },
  "/punjab": { title: "Punjab agricultural intelligence" },
  "/settings": { title: "Settings" },
};

const DashboardLayout: React.FC = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [user, setUser] = useState<{ name: string; email: string } | null>(null);

  // Layout States
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  // Shared field info, restored from the last session so a page reload keeps the active field
  const [selectedFieldData, setSelectedFieldData] = useState<any | null>(() => {
    try {
      const saved = localStorage.getItem("agrisense_selected_field");
      return saved && localStorage.getItem("agrisense_active_field_id") ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [activeFieldId, setActiveFieldId] = useState<string | null>(() =>
    selectedFieldData ? localStorage.getItem("agrisense_active_field_id") || null : null,
  );
  const [areaUnit, setAreaUnit] = useState<"hectares" | "acres">("hectares");

  // Shared map overlay info
  const [mapOverlayMode, setMapOverlayMode] = useState<"none" | "crop" | "moisture">("none");
  const [cropGrid, setCropGrid] = useState<any | null>(null);
  const [moistureGrid, setMoistureGrid] = useState<any | null>(null);

  // Punjab calendar season from the backend ("" until loaded; nothing is guessed here)
  const [currentSeason, setCurrentSeason] = useState<string>("");

  useEffect(() => {
    if (!ApiService.isAuthenticated()) return;
    ApiService.getCurrentSeason()
      .then((data) => {
        if (data?.season_name) {
          setCurrentSeason(data.season_name);
        }
      })
      .catch((err) => {
        console.warn("Could not load the current season:", err);
      });
  }, []);

  useEffect(() => {
    if (!ApiService.isAuthenticated()) {
      navigate("/login");
      return;
    }

    ApiService.getMe()
      .then((data) => setUser(data))
      .catch((err) => {
        // Only a rejected token means the session is over. A network error (backend
        // restarting, offline) must not log the user out.
        if (err?.status === 401 || err?.status === 403) {
          ApiService.logout();
          navigate("/login");
        }
      });
  }, [navigate]);

  // Map overlays belong to one field: clear them when the active field changes so a
  // previous field's crop/moisture pixels are never drawn over a different field.
  useEffect(() => {
    setCropGrid(null);
    setMoistureGrid(null);
    setMapOverlayMode("none");
  }, [activeFieldId]);

  useEffect(() => {
    if (selectedFieldData) {
      localStorage.setItem("agrisense_selected_field", JSON.stringify(selectedFieldData));
      localStorage.setItem("agrisense_active_field_id", activeFieldId || "");
    } else {
      localStorage.removeItem("agrisense_selected_field");
      localStorage.removeItem("agrisense_active_field_id");
    }
  }, [activeFieldId, selectedFieldData]);


  const handleLogout = () => {
    ApiService.logout();
    clearAllAnalysisCache();
    localStorage.removeItem("agrisense_selected_field");
    localStorage.removeItem("agrisense_active_field_id");
    navigate("/");
  };

  const navGroups = [
    {
      label: "Overview",
      items: [{ path: "/home", label: "Home", icon: HomeIcon, match: ["/home"] }],
    },
    {
      label: "Analyse",
      items: [
        { path: "/area-selection", label: "Field Analysis", icon: MapIcon, match: ANALYSIS_PATHS },
        { path: "/history", label: "Field History", icon: History, match: ["/history"] },
        { path: "/weather", label: "Weather", icon: CloudSun, match: ["/weather"] },
        { path: "/punjab", label: "Punjab Intelligence", icon: Wheat, match: ["/punjab"] },
      ],
    },
    {
      label: "Account",
      items: [{ path: "/settings", label: "Settings", icon: Settings, match: ["/settings"] }],
    },
  ];


  const currentDateStr = new Date().toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric"
  });

  const pageTitle = PAGE_TITLES[location.pathname] ?? { title: "AgriSense" };
  const initial = user?.name?.charAt(0).toUpperCase() ?? "";

  return (
    <FieldContext.Provider
      value={{
        activeFieldId,
        setActiveFieldId,
        selectedFieldData,
        setSelectedFieldData,
        areaUnit,
        setAreaUnit,
        mapOverlayMode,
        setMapOverlayMode,
        cropGrid,
        setCropGrid,
        moistureGrid,
        setMoistureGrid,
        user,
        currentSeason,
      }}
    >
      <div className="layout-container">
        {isMobileMenuOpen && (
          <div className="sidebar-backdrop" onClick={() => setIsMobileMenuOpen(false)} />
        )}

        {/* Sidebar */}
        <aside
          className={`sidebar-shell ${isSidebarCollapsed ? "is-collapsed" : ""} ${isMobileMenuOpen ? "mobile-open" : ""}`}
        >
          <div className="sidebar-brand">
            <span className="brand-mark"><LeafMark /></span>
            {!isSidebarCollapsed && (
              <span className="brand-text">
                <span className="brand-name">AgriSense</span>
                <span className="brand-tagline">Field intelligence</span>
              </span>
            )}
          </div>

          <nav className="sidebar-nav" aria-label="Main">
            {navGroups.map((group) => (
              <React.Fragment key={group.label}>
                {!isSidebarCollapsed && <span className="sidebar-section-label">{group.label}</span>}
                {group.items.map((item) => {
                  const isActive = item.match.includes(location.pathname);
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.path}
                      to={item.path}
                      title={isSidebarCollapsed ? item.label : undefined}
                      aria-current={isActive ? "page" : undefined}
                      onClick={(event) => {
                        event.preventDefault();
                        setIsMobileMenuOpen(false);
                        navigate(item.path);
                      }}
                      className={`nav-link-item ${isActive ? "is-active" : ""}`}
                    >
                      <Icon size={18} strokeWidth={1.9} />
                      {!isSidebarCollapsed && <span>{item.label}</span>}
                    </Link>
                  );
                })}
              </React.Fragment>
            ))}
          </nav>

          <div className="sidebar-footer">
            <div className="sidebar-user">
              <span className="avatar">{initial}</span>
              {!isSidebarCollapsed && (
                <>
                  <span className="sidebar-user-meta">
                    <strong>{user?.name ?? " "}</strong>
                    <span>{user?.email ?? " "}</span>
                  </span>
                  <button onClick={handleLogout} className="logout-btn" title="Log out" aria-label="Log out">
                    <LogOut size={16} />
                  </button>
                </>
              )}
            </div>
            {isSidebarCollapsed && (
              <button onClick={handleLogout} className="collapse-btn-desktop" title="Log out" aria-label="Log out">
                <LogOut size={16} />
              </button>
            )}
            <button
              onClick={() => setIsSidebarCollapsed(!isSidebarCollapsed)}
              className="collapse-btn-desktop"
              aria-label={isSidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            >
              {isSidebarCollapsed ? <PanelLeftOpen size={16} /> : <><PanelLeftClose size={16} /><span>Collapse</span></>}
            </button>
          </div>
        </aside>

        {/* Main */}
        <div className="main-shell">
          <header className="app-topbar">
            <div className="topbar-title-group">
              <button
                onClick={() => setIsMobileMenuOpen(!isMobileMenuOpen)}
                className="mobile-menu-toggle topbar-icon-button"
                aria-label="Open menu"
              >
                <Menu size={20} />
              </button>
              <div className="topbar-crumbs">
                {pageTitle.section && (
                  <>
                    <span>{pageTitle.section}</span>
                    <span className="sep">/</span>
                  </>
                )}
                <strong>{pageTitle.title}</strong>
              </div>
            </div>

            <div className="header-meta-group">
              <span className="topbar-chip topbar-chip--season" title="Punjab cropping calendar season for today (not field-specific)">
                <i className="dot" />
                {currentSeason || "Season —"}
              </span>
              <span
                className={`topbar-chip topbar-chip--field ${activeFieldId ? "" : "topbar-chip--muted"}`}
                title="Active field"
              >
                {activeFieldId ? <span className="mono">{activeFieldId}</span> : "No field selected"}
              </span>
              <span className="topbar-chip topbar-chip--date">
                <Calendar size={13} />
                {currentDateStr}
              </span>
              <button
                className="topbar-avatar-btn"
                onClick={() => navigate("/settings")}
                aria-label="Open account settings"
                title={user?.name}
              >
                <span className="avatar">{initial}</span>
              </button>
            </div>
          </header>

          <main className="main-content-scroll">
            <div className="page-container">
              <AppErrorBoundary key={location.pathname}>
              <Suspense
                fallback={
                  <div className="route-loading" role="status" aria-label="Loading">
                    <span className="spinner" />
                  </div>
                }
              >
                <Outlet />
              </Suspense>
              </AppErrorBoundary>
            </div>
          </main>
        </div>
      </div>
    </FieldContext.Provider>
  );
};

export default DashboardLayout;

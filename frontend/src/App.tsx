import { lazy, Suspense } from "react";
import { NavLink, Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";
import { clearToken, getToken } from "./lib/api";
import ProtectedRoute from "./components/ProtectedRoute";

const Login = lazy(() => import("./pages/Login"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Records = lazy(() => import("./pages/Records"));
const MapView = lazy(() => import("./pages/MapView"));
const MobileSettings = lazy(() => import("./pages/MobileSettings"));

function Layout({ children }: { children: React.ReactNode }) {
  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `nav-link ${isActive ? "nav-link-active" : ""}`;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <NavLink to="/dashboard" className="brand-lockup" aria-label="Sapling Verification home">
          <img className="brand-mark" src="/veriforest-mark.svg" alt="" />
          <span>
            <strong>Veriforest</strong>
            <small>FIELD OPERATIONS</small>
          </span>
        </NavLink>
        <div className="sidebar-label">WORKSPACE</div>
        <nav className="sidebar-nav" aria-label="Main navigation">
          <NavLink to="/dashboard" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">◫</span> Overview
          </NavLink>
          <NavLink to="/records" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">≡</span> Observations
          </NavLink>
          <NavLink to="/map" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">⌖</span> Field map
          </NavLink>
          <NavLink to="/mobile-settings" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">⚙</span> Mobile & devices
          </NavLink>
        </nav>
        <div className="sidebar-footer">
          <span className="status-dot" />
          <span>Workspace active</span>
        </div>
      </aside>
      <div className="app-main">
        <header className="topbar">
          <div className="topbar-mobile-brand">
            <img className="brand-mark" src="/veriforest-mark.svg" alt="" />
            <strong>Veriforest</strong>
          </div>
          <div className="topbar-context">
            <span className="status-dot" />
            <span>Field operations</span>
          </div>
          <div className="topbar-actions">
            <button
              onClick={() => {
                clearToken();
                window.location.href = "/login";
              }}
              className="signout-button"
            >
              <span aria-hidden="true">↗</span> Sign out
            </button>
          </div>
        </header>
        <main className="page-content">{children}</main>
        <nav className="mobile-nav" aria-label="Main navigation">
          <NavLink to="/dashboard" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">◫</span><span>Overview</span>
          </NavLink>
          <NavLink to="/records" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">≡</span><span>Records</span>
          </NavLink>
          <NavLink to="/map" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">⌖</span><span>Map</span>
          </NavLink>
          <NavLink to="/mobile-settings" className={linkClass}>
            <span className="nav-icon" aria-hidden="true">⚙</span><span>System</span>
          </NavLink>
        </nav>
      </div>
    </div>
  );
}

export default function App() {
  return (
    <Router>
      <Suspense fallback={<div className="app-loading">Loading workspace…</div>}>
        <Routes>
          <Route
            path="/login"
            element={getToken() ? <Navigate to="/dashboard" replace /> : <Login />}
          />
          <Route element={<ProtectedRoute />}>
            <Route
              path="/dashboard"
              element={
                <Layout>
                  <Dashboard />
                </Layout>
              }
            />
            <Route
              path="/records"
              element={
                <Layout>
                  <Records />
                </Layout>
              }
            />
            <Route
              path="/map"
              element={
                <Layout>
                  <MapView />
                </Layout>
              }
            />
            <Route
              path="/mobile-settings"
              element={
                <Layout>
                  <MobileSettings />
                </Layout>
              }
            />
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </Suspense>
    </Router>
  );
}

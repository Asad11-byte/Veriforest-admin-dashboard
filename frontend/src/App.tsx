import { NavLink, Navigate, Route, BrowserRouter as Router, Routes } from "react-router-dom";
import { clearToken, getToken } from "./lib/api";
import ProtectedRoute from "./components/ProtectedRoute";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Records from "./pages/Records";
import MapView from "./pages/MapView";

function Layout({ children }: { children: React.ReactNode }) {
  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `px-3 py-2 text-sm rounded ${isActive ? "bg-brand-100 text-brand-700" : "text-gray-600 hover:bg-gray-100"}`;

  return (
    <div className="min-h-screen">
      <header className="bg-white border-b px-4 py-3 flex justify-between items-center">
        <span className="font-semibold text-sm">Sapling Verification — Admin</span>
        <nav className="flex gap-1">
          <NavLink to="/dashboard" className={linkClass}>
            Dashboard
          </NavLink>
          <NavLink to="/records" className={linkClass}>
            Records
          </NavLink>
          <NavLink to="/map" className={linkClass}>
            Map
          </NavLink>
          <button
            onClick={() => {
              clearToken();
              window.location.href = "/login";
            }}
            className="px-3 py-2 text-sm text-gray-600 hover:bg-gray-100 rounded"
          >
            Sign out
          </button>
        </nav>
      </header>
      <main className="p-4 max-w-6xl mx-auto">{children}</main>
    </div>
  );
}

export default function App() {
  return (
    <Router>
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
        </Route>
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Router>
  );
}

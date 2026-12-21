import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, setToken } from "../lib/api";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const { access_token } = await api.login(email, password);
      setToken(access_token);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-page">
      <section className="login-story">
        <div className="login-brand">
          <img className="brand-mark" src="/veriforest-mark.svg" alt="" />
          <span>
            <strong>Veriforest</strong>
            <small>FIELD OPERATIONS</small>
          </span>
        </div>
        <div className="login-story-content">
          <h2>Every observation brings a greener future closer.</h2>
          <p>
            Review field submissions, verify species, and understand planting
            activity across your sites — all in one place.
          </p>
        </div>
        <div className="login-proof">
          <span className="status-dot" />
          Secure workspace for authorized administrators
        </div>
      </section>
      <section className="login-form-side">
        <div className="login-form-card">
          <p className="page-eyebrow">WELCOME BACK</p>
          <h1>Sign in to Veriforest</h1>
          <p>Use your administrator account to continue to the field dashboard.</p>
          <form onSubmit={handleSubmit} className="login-form">
            {error && <div className="error-message" role="alert">{error}</div>}
            <div className="login-field">
              <label htmlFor="admin-email">Email address</label>
              <input
                id="admin-email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div className="login-field">
              <label htmlFor="admin-password">Password</label>
              <input
                id="admin-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <button type="submit" disabled={loading} className="primary-button login-submit">
              {loading ? "Signing in…" : "Sign in securely"}
            </button>
          </form>
          <div className="login-hint">
            Access is limited to accounts authorized for this workspace.
          </div>
        </div>
      </section>
    </div>
  );
}

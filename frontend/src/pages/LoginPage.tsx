import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { errorMessage } from "../utils/errors";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email.trim(), password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h1>Entrar</h1>
      <p className="muted" style={{ margin: "4px 0 20px" }}>Acesse sua conta DATAVISION.</p>
      <form onSubmit={onSubmit} noValidate>
        {error && <div className="alert alert-error" role="alert" style={{ marginBottom: 14 }}>{error}</div>}
        <div className="field"><label htmlFor="email">E-mail</label>
          <input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div className="field"><label htmlFor="password">Senha</label>
          <input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></div>
        <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy || !email || !password}>{busy ? "Entrando…" : "Entrar"}</button>
      </form>
      <p className="muted small" style={{ marginTop: 16 }}>Ainda não tem conta? <Link to="/register">Cadastre-se</Link></p>
    </div>
  );
}

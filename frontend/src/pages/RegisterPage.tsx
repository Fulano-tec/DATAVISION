import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { errorMessage } from "../utils/errors";

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: e.target.value });

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (form.password !== form.confirm) return setError("As senhas não coincidem.");
    if (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password))
      return setError("A senha deve ter ao menos 8 caracteres, com letras e números.");
    setBusy(true);
    try {
      await register(form.email.trim(), form.password, form.name.trim());
      navigate("/", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card">
      <h1>Criar conta</h1>
      <p className="muted" style={{ margin: "4px 0 20px" }}>Comece a transformar seus dados em informação.</p>
      <form onSubmit={onSubmit} noValidate>
        {error && <div className="alert alert-error" role="alert" style={{ marginBottom: 14 }}>{error}</div>}
        <div className="field"><label htmlFor="name">Nome</label><input id="name" type="text" autoComplete="name" required value={form.name} onChange={set("name")} /></div>
        <div className="field"><label htmlFor="email">E-mail</label><input id="email" type="email" autoComplete="email" required value={form.email} onChange={set("email")} /></div>
        <div className="field"><label htmlFor="password">Senha</label><input id="password" type="password" autoComplete="new-password" required value={form.password} onChange={set("password")} />
          <div className="hint">Mínimo de 8 caracteres, com letras e números.</div></div>
        <div className="field"><label htmlFor="confirm">Confirmar senha</label><input id="confirm" type="password" autoComplete="new-password" required value={form.confirm} onChange={set("confirm")} /></div>
        <button className="btn" style={{ width: "100%", justifyContent: "center" }} disabled={busy || !form.name || !form.email || !form.password}>{busy ? "Criando…" : "Criar conta"}</button>
      </form>
      <p className="muted small" style={{ marginTop: 16 }}>Já tem conta? <Link to="/login">Entrar</Link></p>
    </div>
  );
}

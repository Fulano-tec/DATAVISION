import { useState, type FormEvent } from "react";
import { ConfirmDialog, ErrorBanner } from "../components/Feedback";
import { useAuth } from "../contexts/AuthContext";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { aiService } from "../services/aiService";
import { authService } from "../services/authService";
import { errorMessage } from "../utils/errors";
import { formatDate } from "../utils/format";

export function SettingsPage() {
  const { user, setUser, logout } = useAuth();
  const toast = useToast();
  const ai = useAsync(() => aiService.status(), []);
  const [name, setName] = useState(user?.full_name ?? "");
  const [pw, setPw] = useState({ current: "", next: "", confirm: "" });
  const [pwError, setPwError] = useState<string | null>(null);
  const [delPw, setDelPw] = useState("");
  const [delOpen, setDelOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  async function saveProfile(e: FormEvent) {
    e.preventDefault(); setBusy(true);
    try { setUser(await authService.updateProfile(name.trim())); toast.success("Perfil atualizado."); }
    catch (err) { toast.error(errorMessage(err)); } finally { setBusy(false); }
  }

  async function changePassword(e: FormEvent) {
    e.preventDefault(); setPwError(null);
    if (pw.next !== pw.confirm) return setPwError("A confirmação não coincide com a nova senha.");
    setBusy(true);
    try { await authService.changePassword(pw.current, pw.next); toast.success("Senha alterada."); setPw({ current: "", next: "", confirm: "" }); }
    catch (err) { setPwError(errorMessage(err)); } finally { setBusy(false); }
  }

  async function deleteAccount() {
    setBusy(true);
    try { await authService.deleteAccount(delPw); toast.success("Conta excluída."); await logout(); }
    catch (err) { toast.error(errorMessage(err)); setBusy(false); }
  }

  return (
    <>
      <div className="page-head"><div><h1>Configurações</h1><p>Gerencie seu perfil, sua segurança e veja o status do DataVision AI.</p></div></div>
      <div className="grid grid-2">
        <form className="card" onSubmit={(e) => void saveProfile(e)}><h2>Perfil</h2>
          <div className="field"><label htmlFor="e">E-mail</label><input id="e" type="email" value={user?.email ?? ""} disabled /></div>
          <div className="field"><label htmlFor="n">Nome</label><input id="n" type="text" minLength={2} maxLength={120} value={name} onChange={(e) => setName(e.target.value)} /></div>
          <p className="hint" style={{ marginBottom: 12 }}>Conta criada em {formatDate(user?.created_at)}</p>
          <button className="btn" disabled={busy || name.trim().length < 2 || name.trim() === user?.full_name}>Salvar</button></form>

        <form className="card" onSubmit={(e) => void changePassword(e)}><h2>Alterar senha</h2>
          <ErrorBanner message={pwError} />
          <div className="field" style={{ marginTop: pwError ? 10 : 0 }}><label htmlFor="cp">Senha atual</label><input id="cp" type="password" autoComplete="current-password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></div>
          <div className="field"><label htmlFor="np">Nova senha</label><input id="np" type="password" autoComplete="new-password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
            <div className="hint">Mínimo de 8 caracteres, com letras e números.</div></div>
          <div className="field"><label htmlFor="cf">Confirmar nova senha</label><input id="cf" type="password" autoComplete="new-password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} /></div>
          <button className="btn" disabled={busy || !pw.current || !pw.next}>Alterar senha</button></form>

        <div className="card"><h2>DataVision AI</h2>
          {ai.data?.ai_configured
            ? <p><span className="badge ai">Ativa</span> Provedor <b>{ai.data.provider}</b> · modelo <b>{ai.data.model}</b>.</p>
            : <><p><span className="badge det">Somente determinística</span></p>
              <p className="muted small" style={{ marginTop: 8 }}>Para habilitar a IA externa, configure <code>AI_PROVIDER</code>, <code>AI_API_KEY</code>, <code>AI_MODEL</code> (e <code>AI_BASE_URL</code> se necessário) no servidor e reinicie o backend. Chaves nunca ficam no navegador.</p></>}
        </div>

        <div className="card"><h2>Zona de perigo</h2>
          <p className="muted small" style={{ marginBottom: 12 }}>Excluir a conta remove permanentemente todos os seus arquivos, conjuntos de dados, relatórios e históricos.</p>
          <button className="btn btn-danger" onClick={() => setDelOpen(true)}>Excluir minha conta</button></div>
      </div>
      <ConfirmDialog open={delOpen} danger busy={busy} title="Excluir conta?" confirmLabel="Excluir definitivamente" confirmDisabled={!delPw}
        message="Esta ação é irreversível. Digite sua senha para confirmar." onConfirm={() => void deleteAccount()} onCancel={() => { setDelOpen(false); setDelPw(""); }}>
        <div className="field"><label htmlFor="dp">Senha</label>
          <input id="dp" type="password" autoComplete="current-password" value={delPw} onChange={(e) => setDelPw(e.target.value)} /></div>
      </ConfirmDialog>
    </>
  );
}

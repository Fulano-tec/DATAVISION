import type { ReactNode } from "react";
import { Inbox } from "lucide-react";

export function Spinner({ label = "Carregando…" }: { label?: string }) {
  return <div className="center" role="status" aria-live="polite"><span className="spinner" /><span>{label}</span></div>;
}

export function ErrorBanner({ message, onRetry }: { message: string | null; onRetry?: () => void }) {
  if (!message) return null;
  return (
    <div className="alert alert-error" role="alert">
      {message}{onRetry && <> <button className="btn btn-sm btn-secondary" style={{ marginLeft: 8 }} onClick={onRetry}>Tentar novamente</button></>}
    </div>
  );
}

export function EmptyState({ title, children, icon }: { title: string; children?: ReactNode; icon?: ReactNode }) {
  return <div className="empty">{icon ?? <Inbox size={34} />}<h3>{title}</h3><div>{children}</div></div>;
}

interface ConfirmProps {
  open: boolean; title: string; message: string; confirmLabel?: string; danger?: boolean; busy?: boolean;
  onConfirm: () => void; onCancel: () => void; children?: ReactNode; confirmDisabled?: boolean;
}
export function ConfirmDialog({ open, title, message, confirmLabel = "Confirmar", danger, busy, onConfirm, onCancel, children, confirmDisabled }: ConfirmProps) {
  if (!open) return null;
  return (
    <div className="modal-back" onClick={onCancel}>
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="dlg-title" onClick={(e) => e.stopPropagation()}>
        <h2 id="dlg-title">{title}</h2>
        <p>{message}</p>
        {children}
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button className="btn btn-secondary" onClick={onCancel} disabled={busy}>Cancelar</button>
          <button className={`btn ${danger ? "btn-danger" : ""}`} onClick={onConfirm} disabled={busy || confirmDisabled}>{busy ? "Aguarde…" : confirmLabel}</button>
        </div>
      </div>
    </div>
  );
}

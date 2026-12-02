import { useState } from "react";
import { Trash2 } from "lucide-react";
import { EmptyState, ErrorBanner, Spinner } from "../components/Feedback";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { datasetService } from "../services/datasetService";
import { historyService } from "../services/historyService";
import type { HistoryItem } from "../types";
import { errorMessage } from "../utils/errors";
import { actionLabel, formatDate, OPERATION_LABELS } from "../utils/format";

const TABS: [string, string][] = [["activity", "Atividades"], ["imports", "Importações"], ["transformations", "Transformações"], ["analyses", "Análises"], ["queries", "Consultas à IA"]];
const ANALYSIS_LABELS: Record<string, string> = { describe: "Resumo estatístico", stats: "Estatísticas de coluna", group_by: "Agrupamento", distribution: "Distribuição", timeseries: "Série temporal", trend: "Tendência", correlation: "Correlação" };

function describe(kind: string, it: HistoryItem): { title: string; detail: string } {
  const d = it.detail;
  if (kind === "activity") return { title: actionLabel(it.title), detail: String(d.summary ?? d.error ?? d.filename ?? d.name ?? "") };
  if (kind === "imports") return { title: it.title, detail: it.status === "failed" ? `Rejeitado: ${d.error ?? ""}` : `${((d.size_bytes ?? 0) / 1024).toFixed(1)} KB · ${String(d.format ?? "").toUpperCase()}` };
  if (kind === "transformations") return { title: OPERATION_LABELS[it.title] ?? it.title, detail: String(d.summary ?? "") };
  if (kind === "analyses") return { title: ANALYSIS_LABELS[it.title] ?? it.title, detail: "" };
  return { title: it.title, detail: `${d.mode === "ai" ? "IA" : "Determinístico"} · ${String(d.answer ?? "").slice(0, 160)}` };
}

export function HistoryPage() {
  const toast = useToast();
  const [kind, setKind] = useState("activity");
  const [datasetId, setDatasetId] = useState("");
  const datasets = useAsync(() => datasetService.list(), []);
  const { data, loading, error, reload } = useAsync(() => historyService.list(kind, datasetId || undefined), [kind, datasetId]);

  async function removeImport(id: string) {
    try { await historyService.removeImport(id); toast.success("Registro removido."); reload(); } catch (e) { toast.error(errorMessage(e)); }
  }

  return (
    <>
      <div className="page-head"><div><h1>Histórico</h1><p>Registro de operações importantes, com data e horário, para auditoria.</p></div>
        {kind !== "activity" && kind !== "imports" && (datasets.data?.length ?? 0) > 0 && (
          <div style={{ minWidth: 220 }}><label htmlFor="hds">Filtrar por conjunto</label>
            <select id="hds" value={datasetId} onChange={(e) => setDatasetId(e.target.value)}><option value="">Todos</option>{datasets.data!.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div>)}
      </div>
      <div className="tabs" role="tablist">{TABS.map(([k, l]) => (
        <a key={k} role="tab" aria-selected={kind === k} className={kind === k ? "active" : ""} href="#" onClick={(e) => { e.preventDefault(); setKind(k); }}>{l}</a>))}</div>
      {loading && !data ? <Spinner /> : error ? <ErrorBanner message={error} onRetry={reload} /> : !data?.length ? (
        <div className="card"><EmptyState title="Nada por aqui ainda">Nenhum registro nesta categoria.</EmptyState></div>
      ) : (
        <div className="card" style={{ padding: 0 }}><div className="table-wrap" style={{ border: 0 }}><table>
          <thead><tr><th>Data e hora</th><th>Item</th><th>Detalhes</th><th>Conjunto</th><th>Status</th><th /></tr></thead>
          <tbody>{data.map((it) => { const x = describe(kind, it); return (
            <tr key={it.id}><td>{formatDate(it.created_at)}</td><td style={{ whiteSpace: "normal", maxWidth: 320 }}><b>{x.title}</b></td>
              <td style={{ whiteSpace: "normal", maxWidth: 420 }} className="muted">{x.detail}</td><td>{it.dataset_name ?? "—"}</td>
              <td>{it.status ? <span className={`badge ${it.status === "failed" || it.status === "unanswerable" ? "bad" : "ok"}`}>{it.status === "failed" ? "Rejeitado" : it.status === "unanswerable" ? "Sem resposta" : it.status === "ok" ? "OK" : "Processado"}</span> : null}</td>
              <td>{kind === "imports" && !it.dataset_id && <button className="icon-btn" aria-label="Remover registro" onClick={() => void removeImport(it.id)}><Trash2 size={16} /></button>}</td></tr>); })}</tbody></table></div></div>
      )}
    </>
  );
}

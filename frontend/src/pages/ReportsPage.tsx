import { useState } from "react";
import { Download, FileText, Trash2 } from "lucide-react";
import { Chart } from "../components/ChartCard";
import { SimpleTable } from "../components/DataTable";
import { ConfirmDialog, EmptyState, ErrorBanner, Spinner } from "../components/Feedback";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { downloadFile } from "../services/api";
import { datasetService } from "../services/datasetService";
import { reportService } from "../services/reportService";
import type { Report } from "../types";
import { errorMessage } from "../utils/errors";
import { formatDate, formatNumber, OPERATION_LABELS } from "../utils/format";

function ReportView({ report, onDelete }: { report: Report; onDelete: () => void }) {
  const toast = useToast();
  const c = report.content;
  const exportAs = (f: "csv" | "xlsx") => downloadFile(`/reports/${report.id}/export?format=${f}`, `relatorio.${f}`).catch((e) => toast.error(errorMessage(e)));
  return (
    <div className="stack">
      <div className="card">
        <div className="row between"><div><h2 style={{ fontSize: "1.35rem" }}>{c.title}</h2>
          <p className="muted small">Conjunto: <b>{c.dataset?.name}</b> ({c.dataset?.original_filename}) · análise em {formatDate(c.generated_at)}</p></div>
          <div className="row"><button className="btn btn-secondary btn-sm" onClick={() => void exportAs("csv")}><Download size={14} />CSV</button>
            <button className="btn btn-secondary btn-sm" onClick={() => void exportAs("xlsx")}><Download size={14} />XLSX</button>
            <button className="btn btn-danger btn-sm" onClick={onDelete}><Trash2 size={14} />Excluir</button></div></div>
        <div className="grid grid-4" style={{ marginTop: 14 }}>
          {(c.indicators ?? []).map((i: { label: string; value: number }) => (
            <div key={i.label} className="card" style={{ boxShadow: "none" }}><div className="muted small">{i.label}</div><div style={{ fontSize: "1.35rem", fontWeight: 700 }}>{formatNumber(i.value)}</div></div>))}
        </div>
      </div>
      {(c.charts ?? []).length > 0 && <div className="grid grid-2">{c.charts.map((ch: { id: string; title: string; kind: "bar" | "line" | "pie"; data: { label: string; value: number }[] }) => (
        <div className="card" key={ch.id}><h3>{ch.title}</h3><Chart kind={ch.kind} data={ch.data} /></div>))}</div>}
      <div className="card"><h2>Resumo estatístico</h2>
        <SimpleTable headers={["Coluna", "Tipo", "Preenchidos", "Ausentes", "Média", "Mínimo", "Máximo"]}
          rows={(c.statistics ?? []).map((s: Record<string, any>) => [s.column, s.dtype, s.count, s.missing, s.mean ?? null,
            typeof s.min === "number" ? s.min : (s.min ?? null), typeof s.max === "number" ? s.max : (s.max ?? null)])} /></div>
      <div className="card"><h2>Problemas encontrados</h2>
        {(c.quality?.issues ?? []).length ? c.quality.issues.map((i: { message: string }, k: number) => <div key={k} className="alert alert-warn">{i.message}</div>) : <p className="muted">Nenhum problema detectado.</p>}</div>
      <div className="card"><h2>Transformações realizadas</h2>
        {(c.transformations ?? []).length ? <ul className="timeline">{c.transformations.map((t: { operation: string; summary: string; created_at: string }, k: number) => (
          <li key={k}><b>{OPERATION_LABELS[t.operation] ?? t.operation}</b> — {t.summary}<div className="muted small">{formatDate(t.created_at)}</div></li>))}</ul> : <p className="muted">Nenhuma.</p>}</div>
      <div className="card"><h2>Resultados das consultas</h2>
        {(c.queries ?? []).length ? c.queries.map((q: { question: string; answer: string; mode: string }, k: number) => (
          <div key={k} style={{ marginBottom: 10 }}><b>{q.question}</b><div className="muted">{q.answer}</div></div>)) : <p className="muted">Nenhuma consulta registrada para este conjunto.</p>}</div>
    </div>
  );
}

export function ReportsPage() {
  const toast = useToast();
  const list = useAsync(() => reportService.list(), []);
  const datasets = useAsync(() => datasetService.list(), []);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const detail = useAsync(() => (selectedId ? reportService.get(selectedId) : Promise.resolve(null)), [selectedId]);
  const ready = (datasets.data ?? []).filter((d) => d.status === "ready");
  const [datasetId, setDatasetId] = useState("");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDel, setConfirmDel] = useState(false);

  async function create() {
    const ds = datasetId || ready[0]?.id;
    if (!ds || !title.trim()) return;
    setBusy(true);
    try {
      const r = await reportService.create(ds, title.trim());
      toast.success("Relatório gerado."); setTitle(""); list.reload(); setSelectedId(r.id);
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  }

  async function remove() {
    if (!selectedId) return;
    setBusy(true);
    try { await reportService.remove(selectedId); toast.success("Relatório excluído."); setSelectedId(null); setConfirmDel(false); list.reload(); }
    catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  }

  return (
    <>
      <div className="page-head"><div><h1>Relatórios</h1><p>Gere relatórios com indicadores, qualidade, transformações, consultas e gráficos — e exporte em CSV ou XLSX.</p></div></div>
      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 320px) minmax(0, 1fr)", alignItems: "start" }}>
        <div className="stack">
          <div className="card"><h2>Novo relatório</h2>
            {ready.length === 0 ? <p className="muted small">Importe e confirme um conjunto de dados para gerar relatórios.</p> : <>
              <div className="field"><label htmlFor="rds">Conjunto de dados</label>
                <select id="rds" value={datasetId || ready[0].id} onChange={(e) => setDatasetId(e.target.value)}>{ready.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div>
              <div className="field"><label htmlFor="rt">Título</label><input id="rt" type="text" maxLength={150} value={title} onChange={(e) => setTitle(e.target.value)} /></div>
              <button className="btn" disabled={busy || !title.trim()} onClick={() => void create()}>{busy ? "Gerando…" : "Gerar relatório"}</button></>}
          </div>
          <div className="card"><h2>Relatórios gerados</h2>
            {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBanner message={list.error} onRetry={list.reload} /> : !list.data?.length ? <p className="muted small">Nenhum relatório ainda.</p> :
              <div className="stack">{list.data.map((r) => (
                <button key={r.id} className="pickable" style={r.id === selectedId ? { borderColor: "var(--accent-2)", background: "#f5f3ff" } : undefined} onClick={() => setSelectedId(r.id)}>
                  <b>{r.title}</b><div className="muted small">{formatDate(r.created_at)}</div></button>))}</div>}
          </div>
        </div>
        <div>
          {!selectedId ? <div className="card"><EmptyState title="Selecione ou gere um relatório" icon={<FileText size={34} />} /></div>
            : detail.loading && !detail.data ? <Spinner /> : detail.error ? <ErrorBanner message={detail.error} /> : detail.data && <ReportView report={detail.data} onDelete={() => setConfirmDel(true)} />}
        </div>
      </div>
      <ConfirmDialog open={confirmDel} danger busy={busy} title="Excluir relatório?" confirmLabel="Excluir" message="Esta ação não pode ser desfeita."
        onConfirm={() => void remove()} onCancel={() => setConfirmDel(false)} />
    </>
  );
}

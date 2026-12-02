import { useState } from "react";
import { CheckCircle2, Wand2 } from "lucide-react";
import { EmptyState, ErrorBanner, Spinner } from "../components/Feedback";
import { SimpleTable } from "../components/DataTable";
import { QualityRing } from "../components/StatCard";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { useDataset } from "../layouts/DatasetLayout";
import { datasetService } from "../services/datasetService";
import type { QualityIssue, QualityReport } from "../types";
import { errorMessage } from "../utils/errors";
import { formatDate, formatNumber, OPERATION_LABELS, TYPE_LABELS } from "../utils/format";

const SEV: Record<string, [string, string]> = { high: ["Alta", "bad"], medium: ["Média", "warn"], low: ["Baixa", ""] };

function Summary({ title, q }: { title: string; q: QualityReport }) {
  return (
    <div className="card row" style={{ gap: 20 }}>
      <QualityRing score={q.score} />
      <div><h3>{title}</h3>
        <ul style={{ margin: "6px 0 0", paddingLeft: 18 }} className="small">
          <li>{formatNumber(q.total_rows)} registros · {q.total_columns} colunas</li>
          <li>{formatNumber(q.duplicate_rows)} duplicata(s)</li>
          <li>{formatNumber(q.missing_cells)} valor(es) ausente(s) ({q.missing_pct}%)</li>
          <li>{formatNumber(q.inconsistent_cells)} inconsistência(s)</li>
        </ul></div>
    </div>
  );
}

export function QualityPage() {
  const { dataset, reload: reloadDataset } = useDataset();
  const toast = useToast();
  const quality = useAsync(() => datasetService.quality(dataset.id), [dataset.id]);
  const history = useAsync(() => datasetService.transformations(dataset.id), [dataset.id]);
  const [busy, setBusy] = useState<string | null>(null);

  async function fix(issue: QualityIssue) {
    if (!issue.suggestion) return;
    setBusy(issue.type + issue.column);
    try {
      const r = await datasetService.transform(dataset.id, issue.suggestion.operation, issue.suggestion.params);
      toast.success(r.transformation.summary);
      quality.reload(); history.reload(); reloadDataset();
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(null); }
  }

  if (quality.loading && !quality.data) return <Spinner />;
  if (quality.error || !quality.data) return <ErrorBanner message={quality.error} onRetry={quality.reload} />;
  const { original, current } = quality.data;
  const changed = original.score !== current.score || original.total_rows !== current.total_rows;

  return (
    <div className="stack">
      <div className="grid grid-2">
        <Summary title="Qualidade atual" q={current} />
        {changed && <Summary title="Qualidade na importação" q={original} />}
      </div>

      <div className="card">
        <h2>Problemas encontrados</h2>
        {current.issues.length === 0 ? (
          <EmptyState title="Nenhum problema detectado" icon={<CheckCircle2 size={34} color="#16a34a" />}>Os dados passaram em todas as verificações automáticas.</EmptyState>
        ) : current.issues.map((i, k) => (
          <div className="issue" key={k}>
            <div><span className={`badge ${SEV[i.severity][1]}`}>{SEV[i.severity][0]}</span> <span style={{ marginLeft: 8 }}>{i.message}</span></div>
            {i.suggestion && (
              <button className="btn btn-sm btn-secondary" disabled={busy !== null} onClick={() => void fix(i)}>
                <Wand2 size={14} />{busy === i.type + i.column ? "Aplicando…" : `Corrigir: ${OPERATION_LABELS[i.suggestion.operation] ?? i.suggestion.operation}`}
              </button>)}
          </div>))}
      </div>

      <div className="card">
        <h2>Colunas</h2>
        <SimpleTable headers={["Coluna", "Tipo", "Ausentes", "% ausentes", "Distintos", "Inválidos", "Problemas"]}
          rows={current.columns.map((c) => [c.name, TYPE_LABELS[c.dtype] ?? c.dtype, c.missing, c.missing_pct, c.unique, c.invalid, c.problems])} />
      </div>

      <div className="card">
        <h2>Transformações aplicadas</h2>
        {history.data && history.data.length ? (
          <ul className="timeline">{history.data.map((t) => (
            <li key={t.id}><b>{OPERATION_LABELS[t.operation] ?? t.operation}</b> — {t.summary}
              <div className="muted small">{formatDate(t.created_at)} · {formatNumber(t.rows_before)} → {formatNumber(t.rows_after)} registros</div></li>))}</ul>
        ) : <p className="muted">Nenhuma transformação registrada.</p>}
        <p className="hint" style={{ marginTop: 10 }}>O arquivo original é sempre preservado e pode ser restaurado na aba Transformação.</p>
      </div>
    </div>
  );
}

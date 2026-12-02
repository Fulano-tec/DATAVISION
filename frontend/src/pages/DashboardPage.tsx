import { useState } from "react";
import { Link } from "react-router-dom";
import { Database, FileSpreadsheet, Gauge, Rows3, Upload } from "lucide-react";
import { ChartCard } from "../components/ChartCard";
import { EmptyState, ErrorBanner, Spinner } from "../components/Feedback";
import { QualityRing, StatCard } from "../components/StatCard";
import { useAsync } from "../hooks/useAsync";
import { analyticsService } from "../services/analyticsService";
import { actionLabel, formatDate, formatNumber, OPERATION_LABELS } from "../utils/format";

export function DashboardPage() {
  const [datasetId, setDatasetId] = useState<string | undefined>();
  const { data, loading, error, reload } = useAsync(() => analyticsService.dashboard(datasetId), [datasetId]);

  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error} onRetry={reload} />;
  const sel = data.selected;

  return (
    <>
      <div className="page-head">
        <div><h1>Dashboard</h1><p>Visão geral dos seus dados e atividades.</p></div>
        {data.datasets.length > 0 && (
          <div style={{ minWidth: 240 }}>
            <label htmlFor="ds">Conjunto de dados analisado</label>
            <select id="ds" value={sel?.id ?? ""} onChange={(e) => setDatasetId(e.target.value)}>
              {data.datasets.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </div>
        )}
      </div>

      <div className="grid grid-4">
        <StatCard icon={<Database size={20} />} label="Conjuntos de dados" value={formatNumber(data.totals.datasets)} />
        <StatCard icon={<Rows3 size={20} />} label="Registros processados" value={formatNumber(data.totals.records)} />
        <StatCard icon={<FileSpreadsheet size={20} />} label="Arquivos importados" value={formatNumber(data.totals.files)} />
        <StatCard icon={<Gauge size={20} />} label="Qualidade média" value={data.average_quality == null ? "—" : `${formatNumber(data.average_quality)}/100`} />
      </div>

      {!sel ? (
        <div className="card" style={{ marginTop: 18 }}>
          <EmptyState title="Nenhum conjunto de dados ainda" icon={<Upload size={34} />}>
            Importe uma planilha CSV ou XLSX para ver indicadores e gráficos reais aqui.<br />
            <Link className="btn" style={{ marginTop: 14 }} to="/import">Importar dados</Link>
          </EmptyState>
        </div>
      ) : (
        <>
          <div className="card row" style={{ marginTop: 18, gap: 24 }}>
            <QualityRing score={sel.quality.score} />
            <div>
              <h2>{sel.name}</h2>
              <p className="muted">{formatNumber(sel.rows)} registros · {sel.columns} colunas</p>
              <p className="small" style={{ marginTop: 8 }}>
                {sel.quality.duplicate_rows} duplicata(s) · {formatNumber(sel.quality.missing_cells)} valor(es) ausente(s) · {sel.quality.inconsistent_cells} inconsistência(s)
              </p>
              <Link to={`/datasets/${sel.id}/quality`} className="small">Ver relatório de qualidade →</Link>
            </div>
          </div>
          {sel.charts.length === 0 ? (
            <div className="card" style={{ marginTop: 18 }}><EmptyState title="Dados insuficientes para gráficos automáticos">
              Este conjunto não possui combinações de colunas (categoria, valor numérico, data) para gerar gráficos. Use a aba Análises.</EmptyState></div>
          ) : (
            <div className="grid grid-2" style={{ marginTop: 18 }}>
              {sel.charts.map((c) => <ChartCard key={c.id} title={c.title} kind={c.kind} data={c.data} />)}
            </div>
          )}
        </>
      )}

      <div className="grid grid-2" style={{ marginTop: 18 }}>
        <div className="card"><h2>Últimas atividades</h2>
          {data.recent_activity.length === 0 ? <p className="muted">Nenhuma atividade registrada.</p> : (
            <ul className="timeline">{data.recent_activity.map((a, i) => (
              <li key={i}><div>{actionLabel(a.action)}</div><div className="muted small">{formatDate(a.created_at)}</div></li>))}</ul>)}
        </div>
        <div className="card"><h2>Histórico de processamento</h2>
          {data.processing_history.length === 0 ? <p className="muted">Nenhum processamento ainda.</p> : (
            <ul className="timeline">{data.processing_history.map((h) => (
              <li key={h.id}><div><b>{OPERATION_LABELS[h.operation] ?? h.operation}</b> · {h.dataset ?? "—"}</div>
                <div className="muted small">{h.summary} · {formatDate(h.created_at)}</div></li>))}</ul>)}
        </div>
      </div>
    </>
  );
}

import { useState } from "react";
import { ErrorBanner, Spinner } from "../components/Feedback";
import { ResultView } from "../components/ResultView";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { useDataset } from "../layouts/DatasetLayout";
import { analyticsService } from "../services/analyticsService";
import type { Analysis } from "../types";
import { errorMessage } from "../utils/errors";
import { formatDate } from "../utils/format";

const KINDS: [string, string][] = [["describe", "Resumo estatístico geral"], ["stats", "Estatísticas de uma coluna"], ["group_by", "Agrupamento / comparação"],
  ["distribution", "Distribuição de valores"], ["timeseries", "Série temporal"], ["trend", "Tendência"], ["correlation", "Correlação numérica"]];
const AGGS: [string, string][] = [["sum", "Soma"], ["mean", "Média"], ["median", "Mediana"], ["min", "Mínimo"], ["max", "Máximo"], ["count", "Contagem"]];

function Sel({ k, label, options, optional, p, set }: {
  k: string; label: string; options: string[]; optional?: boolean; p: Record<string, string>; set: (k: string, v: string) => void;
}) {
  return (
    <div><label htmlFor={`f-${k}`}>{label}</label>
      <select id={`f-${k}`} value={p[k] ?? (optional ? "" : options[0] ?? "")} onChange={(e) => set(k, e.target.value)}>
        {optional && <option value="">(nenhuma)</option>}{options.map((o) => <option key={o}>{o}</option>)}</select></div>
  );
}

export function AnalysisPage() {
  const { dataset } = useDataset();
  const toast = useToast();
  const sugg = useAsync(() => analyticsService.suggestions(dataset.id), [dataset.id, dataset.row_count]);
  const hist = useAsync(() => analyticsService.history(dataset.id), [dataset.id]);
  const cols = dataset.columns;
  const numeric = cols.filter((c) => c.dtype === "integer" || c.dtype === "float").map((c) => c.name);
  const dates = cols.filter((c) => c.dtype === "datetime").map((c) => c.name);
  const groupable = cols.filter((c) => c.dtype !== "datetime" && c.dtype !== "float").map((c) => c.name);

  const [kind, setKind] = useState("describe");
  const [p, setP] = useState<Record<string, string>>({ agg: "count", order: "desc", limit: "10", freq: "auto", bins: "10" });
  const [result, setResult] = useState<Analysis | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: string, v: string) => setP((old) => ({ ...old, [k]: v }));

  async function run(k: string, params: Record<string, unknown>) {
    setBusy(true); setError(null);
    try { setResult(await analyticsService.run(dataset.id, k, params)); hist.reload(); }
    catch (e) { setError(errorMessage(e)); toast.error(errorMessage(e)); } finally { setBusy(false); }
  }

  function manualParams(): Record<string, unknown> {
    const clean = (v?: string) => (v ? v : undefined);
    switch (kind) {
      case "stats": return { column: p.column ?? cols[0]?.name };
      case "distribution": return { column: p.column ?? cols[0]?.name, bins: Number(p.bins) };
      case "group_by": return { by: p.by ?? groupable[0], value: clean(p.value), value2: clean(p.value2), agg: p.value ? p.agg : "count", order: p.order, limit: Number(p.limit) };
      case "timeseries": case "trend":
        return { date: p.date ?? dates[0], value: clean(p.value), value2: clean(p.value2), agg: p.value ? p.agg : "count", freq: p.freq };
      default: return {};
    }
  }

  return (
    <div className="grid" style={{ gridTemplateColumns: "minmax(0, 340px) minmax(0, 1fr)", alignItems: "start" }}>
      <div className="stack">
        <div className="card"><h2>Análises sugeridas</h2>
          <p className="muted small" style={{ marginBottom: 10 }}>Escolhidas automaticamente pelos tipos das colunas.</p>
          {sugg.loading && !sugg.data ? <Spinner /> : sugg.data?.length ? (
            <div className="stack">{sugg.data.map((s) => <button key={s.id} className="pickable" disabled={busy} onClick={() => void run(s.kind, s.params)}>{s.title}</button>)}</div>
          ) : <p className="muted small">Sem sugestões para este conjunto.</p>}
        </div>
        <div className="card"><h2>Análise personalizada</h2>
          <div className="field"><label htmlFor="kind">Tipo</label>
            <select id="kind" value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
          <div className="stack">
            {(kind === "stats" || kind === "distribution") && <Sel k="column" label="Coluna" options={cols.map((c) => c.name)} p={p} set={set} />}
            {kind === "group_by" && <><Sel k="by" label="Agrupar por" options={groupable} p={p} set={set} />
              <Sel k="value" label="Valor (coluna numérica)" options={numeric} optional p={p} set={set} />
              {p.value && <Sel k="value2" label="Multiplicar por (opcional, ex.: quantidade)" options={numeric.filter((n) => n !== p.value)} optional p={p} set={set} />}
              {p.value && <div><label htmlFor="f-agg">Agregação</label><select id="f-agg" value={p.agg} onChange={(e) => set("agg", e.target.value)}>{AGGS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>}
              <div><label htmlFor="f-order">Ordem</label><select id="f-order" value={p.order} onChange={(e) => set("order", e.target.value)}><option value="desc">Maiores primeiro</option><option value="asc">Menores primeiro</option></select></div></>}
            {(kind === "timeseries" || kind === "trend") && <><Sel k="date" label="Coluna de data" options={dates} p={p} set={set} />
              <Sel k="value" label="Valor (opcional)" options={numeric} optional p={p} set={set} />
              {p.value && <Sel k="value2" label="Multiplicar por (opcional)" options={numeric.filter((n) => n !== p.value)} optional p={p} set={set} />}
              {p.value && <div><label htmlFor="f-agg2">Agregação</label><select id="f-agg2" value={p.agg} onChange={(e) => set("agg", e.target.value)}>{AGGS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>}
              <div><label htmlFor="f-freq">Período</label><select id="f-freq" value={p.freq} onChange={(e) => set("freq", e.target.value)}>
                <option value="auto">Automático</option><option value="D">Dia</option><option value="W">Semana</option><option value="M">Mês</option><option value="Q">Trimestre</option><option value="Y">Ano</option></select></div></>}
          </div>
          <button className="btn" style={{ marginTop: 14 }} disabled={busy} onClick={() => void run(kind, manualParams())}>{busy ? "Calculando…" : "Executar análise"}</button>
        </div>
      </div>

      <div className="stack">
        <ErrorBanner message={error} />
        <div className="card"><h2>Resultado</h2>
          {busy ? <Spinner label="Calculando…" /> : result ? <ResultView kind={result.kind} result={result.result} /> :
            <p className="muted">Escolha uma análise sugerida ou configure uma análise personalizada. Todos os cálculos usam os dados reais do conjunto.</p>}
        </div>
        <div className="card"><h2>Histórico de análises</h2>
          {hist.data?.length ? <ul className="timeline">{hist.data.map((a) => (
            <li key={a.id}><button className="chip" onClick={() => setResult(a)}>{KINDS.find(([k]) => k === a.kind)?.[1] ?? a.kind}</button>
              <span className="muted small"> {formatDate(a.created_at)}</span></li>))}</ul> : <p className="muted">Nenhuma análise executada.</p>}
        </div>
      </div>
    </div>
  );
}

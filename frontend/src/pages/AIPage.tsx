import { useState, type FormEvent } from "react";
import { Cpu, Send, Sparkles } from "lucide-react";
import { EmptyState, ErrorBanner, Spinner } from "../components/Feedback";
import { ResultView } from "../components/ResultView";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { aiService } from "../services/aiService";
import { datasetService } from "../services/datasetService";
import type { AIQuery } from "../types";
import { errorMessage } from "../utils/errors";
import { formatDate } from "../utils/format";

const EXAMPLES = ["Qual produto apresentou maior faturamento?", "Qual categoria possui maior quantidade de vendas?", "Qual foi a média de preços?",
  "Existem valores inconsistentes?", "Quais foram os meses com maior movimentação?", "Quais informações merecem atenção?"];

export function ModeBadge({ mode }: { mode: string }) {
  return mode === "ai"
    ? <span className="badge ai"><Sparkles size={11} style={{ verticalAlign: -1 }} /> Análise assistida por IA</span>
    : <span className="badge det"><Cpu size={11} style={{ verticalAlign: -1 }} /> Análise determinística</span>;
}

export function AIPage() {
  const toast = useToast();
  const datasets = useAsync(() => datasetService.list(), []);
  const status = useAsync(() => aiService.status(), []);
  const [datasetId, setDatasetId] = useState("");
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<"auto" | "deterministic" | "ai">("auto");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [current, setCurrent] = useState<AIQuery | null>(null);

  const ready = (datasets.data ?? []).filter((d) => d.status === "ready");
  const selected = datasetId || ready[0]?.id || "";
  const history = useAsync(() => (selected ? aiService.history(selected) : Promise.resolve([])), [selected]);
  const aiOn = status.data?.ai_configured ?? false;

  async function ask(e?: FormEvent) {
    e?.preventDefault();
    if (!selected || question.trim().length < 3) return;
    setBusy(true); setError(null);
    try { setCurrent(await aiService.query(selected, question.trim(), mode)); history.reload(); }
    catch (err) { setError(errorMessage(err)); toast.error(errorMessage(err)); } finally { setBusy(false); }
  }

  if (datasets.loading && !datasets.data) return <Spinner />;
  if (!ready.length) return (
    <><div className="page-head"><div><h1>DataVision AI</h1></div></div>
      <div className="card"><EmptyState title="Importe um conjunto de dados primeiro" icon={<Sparkles size={34} />}>As perguntas são respondidas com base nos seus dados reais.</EmptyState></div></>
  );

  return (
    <>
      <div className="page-head"><div><h1>DataVision AI</h1><p>Pergunte em português sobre os seus dados. Os números são sempre calculados pelo servidor a partir dos dados reais.</p></div>
        <div style={{ minWidth: 240 }}><label htmlFor="aids">Conjunto de dados</label>
          <select id="aids" value={selected} onChange={(e) => { setDatasetId(e.target.value); setCurrent(null); }}>{ready.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select></div></div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1fr)", gap: 18 }}>
        <form className="card" onSubmit={(e) => void ask(e)}>
          <label htmlFor="q">Sua pergunta</label>
          <textarea id="q" maxLength={500} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ex.: Qual produto apresentou maior faturamento?" />
          <div style={{ marginTop: 8 }}>{EXAMPLES.map((ex) => <button type="button" key={ex} className="chip" onClick={() => setQuestion(ex)}>{ex}</button>)}</div>
          <div className="row between" style={{ marginTop: 10 }}>
            <div className="row" role="radiogroup" aria-label="Modo de análise">
              {([["auto", "Automático"], ["deterministic", "Determinístico"], ["ai", "Assistido por IA"]] as const).map(([k, l]) => (
                <label key={k} style={{ display: "flex", gap: 6, alignItems: "center", margin: 0, fontWeight: 500 }}>
                  <input type="radio" name="mode" checked={mode === k} disabled={k === "ai" && !aiOn} onChange={() => setMode(k)} />{l}</label>))}
            </div>
            <button className="btn" disabled={busy || question.trim().length < 3}><Send size={16} />{busy ? "Analisando…" : "Perguntar"}</button>
          </div>
          <p className="hint" style={{ marginTop: 8 }}>
            {aiOn ? `IA configurada (${status.data?.provider} · ${status.data?.model}). Ela só recebe o esquema das colunas e os resultados já calculados.`
              : "IA externa não configurada neste servidor: as perguntas usam o interpretador determinístico (regras + cálculos reais)."}</p>
        </form>

        <ErrorBanner message={error} />
        {busy && <Spinner label="Interpretando e calculando…" />}
        {current && !busy && (
          <div className="card">
            <div className="row between"><span className="chat-q">{current.question}</span><ModeBadge mode={current.mode} /></div>
            <div className="answer" style={{ margin: "12px 0" }}>{current.answer}</div>
            {current.warnings.map((w, i) => <div key={i} className="alert alert-warn">{w}</div>)}
            {current.status === "ok" && current.result && (
              <div style={{ marginTop: 14 }}>
                <h3 style={{ marginBottom: 8 }}>Resultado verificável</h3>
                <ResultView kind={current.result.operation} result={current.result.data} />
                <p className="hint" style={{ marginTop: 8 }}>Baseado em {current.result.rows_considered} registro(s).</p>
                <details style={{ marginTop: 10 }}><summary>Ver plano de consulta executado</summary><pre>{JSON.stringify(current.plan, null, 2)}</pre></details>
              </div>)}
          </div>)}

        <div className="card"><h2>Consultas anteriores</h2>
          {history.data?.length ? <ul className="timeline">{history.data.map((h) => (
            <li key={h.id}><button className="chip" onClick={() => setCurrent(h)}>{h.question}</button><ModeBadge mode={h.mode} />
              <span className="muted small"> {formatDate(h.created_at)}</span></li>))}</ul> : <p className="muted">Nenhuma consulta feita neste conjunto.</p>}
        </div>
      </div>
    </>
  );
}

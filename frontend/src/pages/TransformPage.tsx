import { useState } from "react";
import { RotateCcw } from "lucide-react";
import { ConfirmDialog, ErrorBanner } from "../components/Feedback";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { useDataset } from "../layouts/DatasetLayout";
import { datasetService } from "../services/datasetService";
import { errorMessage } from "../utils/errors";
import { formatDate, formatNumber, OPERATION_LABELS, TYPE_LABELS } from "../utils/format";

const OPS = ["remove_duplicates", "fill_missing", "standardize_text", "convert_type", "normalize_dates", "drop_empty_columns", "filter_rows", "select_columns"];
const FILTER_OPS: [string, string][] = [["eq", "igual a"], ["ne", "diferente de"], ["gt", "maior que"], ["gte", "maior ou igual a"], ["lt", "menor que"],
  ["lte", "menor ou igual a"], ["contains", "contém"], ["not_contains", "não contém"], ["in", "está em (separar por vírgula)"], ["is_null", "está vazio"], ["not_null", "não está vazio"]];

function ColumnPicker({ columns, value, onChange }: { columns: string[]; value: string[]; onChange: (v: string[]) => void }) {
  const toggle = (c: string) => onChange(value.includes(c) ? value.filter((x) => x !== c) : [...value, c]);
  return (
    <div className="checks">
      {columns.length === 0 && <span className="muted small">Nenhuma coluna aplicável.</span>}
      {columns.map((c) => <label key={c}><input type="checkbox" checked={value.includes(c)} onChange={() => toggle(c)} />{c}</label>)}
    </div>
  );
}

export function TransformPage() {
  const { dataset, reload } = useDataset();
  const toast = useToast();
  const history = useAsync(() => datasetService.transformations(dataset.id), [dataset.id]);
  const all = dataset.columns.map((c) => c.name);
  const textCols = dataset.columns.filter((c) => c.dtype === "text").map((c) => c.name);

  const [op, setOp] = useState(OPS[0]);
  const [cols, setCols] = useState<string[]>([]);
  const [strategy, setStrategy] = useState("median");
  const [fillValue, setFillValue] = useState("");
  const [mode, setMode] = useState("trim");
  const [column, setColumn] = useState(all[0] ?? "");
  const [to, setTo] = useState("text");
  const [operator, setOperator] = useState("eq");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);

  function buildParams(): Record<string, unknown> {
    switch (op) {
      case "remove_duplicates": return cols.length ? { subset: cols } : {};
      case "fill_missing": return { columns: cols, strategy, ...(strategy === "constant" ? { value: fillValue } : {}) };
      case "standardize_text": return { columns: cols.length ? cols : textCols, mode };
      case "convert_type": return { column, to };
      case "normalize_dates": return { column };
      case "filter_rows": return { column, operator, ...(operator === "is_null" || operator === "not_null" ? {} : { value }) };
      case "select_columns": return { columns: cols };
      default: return {};
    }
  }

  function changeOp(next: string) { setOp(next); setCols([]); setError(null); }

  async function apply() {
    setBusy(true); setError(null);
    try {
      const r = await datasetService.transform(dataset.id, op, buildParams());
      toast.success(r.transformation.summary);
      history.reload(); reload();
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }

  async function reset() {
    setBusy(true);
    try {
      await datasetService.reset(dataset.id);
      toast.success("Dados restaurados a partir do arquivo original.");
      setConfirmReset(false); history.reload(); reload();
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  }

  const needsCols = ["fill_missing", "select_columns"].includes(op);
  const disabled = busy || (needsCols && cols.length === 0) || (op === "filter_rows" && !["is_null", "not_null"].includes(operator) && value === "");

  return (
    <div className="stack">
      <div className="card">
        <div className="row between"><h2>Aplicar transformação</h2>
          <button className="btn btn-secondary btn-sm" onClick={() => setConfirmReset(true)}><RotateCcw size={14} />Restaurar original</button></div>
        <p className="muted small" style={{ marginBottom: 14 }}>O arquivo original nunca é alterado. Cada operação é registrada no histórico.</p>
        <ErrorBanner message={error} />
        <div className="form-grid" style={{ marginTop: 10 }}>
          <div><label htmlFor="op">Operação</label>
            <select id="op" value={op} onChange={(e) => changeOp(e.target.value)}>{OPS.map((o) => <option key={o} value={o}>{OPERATION_LABELS[o]}</option>)}</select></div>
          {op === "fill_missing" && <div><label htmlFor="st">Estratégia</label>
            <select id="st" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
              <option value="median">Mediana (numéricas)</option><option value="mean">Média (numéricas)</option><option value="mode">Valor mais frequente</option>
              <option value="constant">Valor fixo</option><option value="forward_fill">Repetir valor anterior</option><option value="drop_rows">Remover registros</option></select></div>}
          {op === "fill_missing" && strategy === "constant" && <div><label htmlFor="fv">Valor</label><input id="fv" type="text" value={fillValue} onChange={(e) => setFillValue(e.target.value)} /></div>}
          {op === "standardize_text" && <div><label htmlFor="md">Padrão</label>
            <select id="md" value={mode} onChange={(e) => setMode(e.target.value)}><option value="trim">Remover espaços extras</option><option value="lower">minúsculas</option>
              <option value="upper">MAIÚSCULAS</option><option value="title">Primeira Letra Maiúscula</option></select></div>}
          {(op === "convert_type" || op === "normalize_dates" || op === "filter_rows") && <div><label htmlFor="col">Coluna</label>
            <select id="col" value={column} onChange={(e) => setColumn(e.target.value)}>{all.map((c) => <option key={c}>{c}</option>)}</select></div>}
          {op === "convert_type" && <div><label htmlFor="to">Converter para</label>
            <select id="to" value={to} onChange={(e) => setTo(e.target.value)}>{Object.entries(TYPE_LABELS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>}
          {op === "filter_rows" && <div><label htmlFor="fo">Manter registros em que a coluna</label>
            <select id="fo" value={operator} onChange={(e) => setOperator(e.target.value)}>{FILTER_OPS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>}
          {op === "filter_rows" && !["is_null", "not_null"].includes(operator) && <div><label htmlFor="fval">Valor</label><input id="fval" type="text" value={value} onChange={(e) => setValue(e.target.value)} /></div>}
        </div>
        {["remove_duplicates", "fill_missing", "standardize_text", "select_columns"].includes(op) && (
          <div className="field" style={{ marginTop: 14 }}>
            <label>{op === "remove_duplicates" ? "Considerar apenas estas colunas (vazio = todas)" : op === "standardize_text" ? "Colunas de texto (vazio = todas)" : op === "select_columns" ? "Colunas a manter" : "Colunas"}</label>
            <ColumnPicker columns={op === "standardize_text" ? textCols : all} value={cols} onChange={setCols} />
          </div>)}
        <button className="btn" style={{ marginTop: 14 }} disabled={disabled} onClick={() => void apply()}>{busy ? "Aplicando…" : "Aplicar"}</button>
      </div>

      <div className="card">
        <h2>Histórico de processamento</h2>
        {history.data?.length ? (
          <ul className="timeline">{history.data.map((t) => (
            <li key={t.id}><b>{OPERATION_LABELS[t.operation] ?? t.operation}</b> — {t.summary}
              <div className="muted small">{formatDate(t.created_at)} · registros {formatNumber(t.rows_before)} → {formatNumber(t.rows_after)} · colunas {t.columns_before} → {t.columns_after}</div></li>))}</ul>
        ) : <p className="muted">Nenhuma transformação ainda.</p>}
      </div>
      <ConfirmDialog open={confirmReset} busy={busy} title="Restaurar dados originais?" confirmLabel="Restaurar"
        message="Todas as transformações aplicadas serão desfeitas e a cópia de trabalho será refeita a partir do arquivo original. O histórico é mantido."
        onConfirm={() => void reset()} onCancel={() => setConfirmReset(false)} />
    </div>
  );
}

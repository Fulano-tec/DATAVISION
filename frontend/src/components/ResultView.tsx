import { Chart } from "./ChartCard";
import { SimpleTable } from "./DataTable";
import { formatNumber } from "../utils/format";
import { TYPE_LABELS } from "../utils/format";

type R = Record<string, any>;

/** Renderiza o resultado de uma análise/consulta conforme o tipo da operação. */
export function ResultView({ kind, result }: { kind: string; result: R }) {
  switch (kind) {
    case "group_by": {
      const data = result.data ?? [];
      return (
        <div className="stack">
          <p className="muted small">{result.value_label ?? "Resultado"} por <b>{result.by}</b> — {result.shown} de {result.total_groups} grupo(s)
            {result.total != null && <> · total {formatNumber(result.total)}</>}</p>
          <Chart kind={data.length >= 2 && data.length <= 6 && result.aggregation === "count" ? "pie" : "bar"} data={data} />
          <SimpleTable headers={[result.by, result.value_label ?? "Valor"]} rows={data.map((d: R) => [d.label, d.value])} />
        </div>
      );
    }
    case "distribution":
      return <div className="stack"><p className="muted small">Distribuição de <b>{result.column}</b> ({result.count} valores)</p><Chart kind="bar" data={result.data ?? []} /></div>;
    case "timeseries":
    case "trend": {
      const t = result.trend;
      const word: Record<string, string> = { up: "crescente", down: "decrescente", stable: "estável" };
      return (
        <div className="stack">
          <p className="muted small">{result.value_label ?? "Registros"} por período ({result.freq})</p>
          {t && <div className="alert alert-info">Tendência <b>{word[t.direction]}</b> em {t.periods} períodos
            {t.change_pct != null && <> · variação de {formatNumber(t.change_pct)}% entre o primeiro e o último</>}.</div>}
          <Chart kind="line" data={result.data ?? []} />
          {result.highlights?.max && <p className="small">Maior: <b>{result.highlights.max.label}</b> ({formatNumber(result.highlights.max.value)}) ·
            Menor: <b>{result.highlights.min?.label}</b> ({formatNumber(result.highlights.min?.value)})</p>}
        </div>
      );
    }
    case "correlation":
      return (
        <SimpleTable headers={["Coluna A", "Coluna B", "Correlação (r)", "Força"]}
          rows={(result.pairs ?? []).map((p: R) => [p.a, p.b, p.r, `${p.strength} ${p.direction}`])} />
      );
    case "stats": {
      const keys: [string, string][] = [["count", "Preenchidos"], ["missing", "Ausentes"], ["sum", "Soma"], ["mean", "Média"], ["median", "Mediana"],
        ["mode", "Moda"], ["min", "Mínimo"], ["max", "Máximo"], ["std", "Desvio padrão"], ["unique", "Distintos"]];
      const rows = keys.filter(([k]) => result[k] != null).map(([k, l]) => [l, typeof result[k] === "number" ? result[k] : String(result[k])]);
      return (
        <div className="stack">
          <p className="muted small">Coluna <b>{result.column}</b> ({TYPE_LABELS[result.dtype] ?? result.dtype})</p>
          <SimpleTable headers={["Medida", "Valor"]} rows={rows as (string | number)[][]} />
          {result.top_values && <Chart kind="bar" data={result.top_values} />}
        </div>
      );
    }
    case "describe":
      return (
        <SimpleTable headers={["Coluna", "Tipo", "Preenchidos", "Ausentes", "Média", "Mínimo", "Máximo"]}
          rows={(result.columns ?? []).map((c: R) => [c.column, TYPE_LABELS[c.dtype] ?? c.dtype, c.count, c.missing, c.mean ?? null,
            typeof c.min === "number" ? c.min : (c.min ?? null), typeof c.max === "number" ? c.max : (c.max ?? null)])} />
      );
    case "aggregate":
      return <div className="stat"><div><div className="val" style={{ fontSize: "2rem", fontWeight: 700 }}>{formatNumber(result.result)}</div><div className="lab muted">{result.value_label}</div></div></div>;
    case "count_rows":
      return <p><b>{formatNumber(result.rows)}</b> registros · <b>{result.columns}</b> colunas</p>;
    case "quality_summary":
      return (
        <div className="stack">
          <p>Pontuação de qualidade: <b>{formatNumber(result.score)}/100</b></p>
          {(result.issues ?? []).map((i: R, k: number) => <div key={k} className="alert alert-warn">{i.message}</div>)}
        </div>
      );
    default:
      return <pre>{JSON.stringify(result, null, 2)}</pre>;
  }
}

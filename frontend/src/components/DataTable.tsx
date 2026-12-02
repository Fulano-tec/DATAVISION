import { formatCell } from "../utils/format";
import { TYPE_LABELS } from "../utils/format";

export function DataTable({ columns, rows, showTypes = true }: {
  columns: { name: string; dtype?: string }[]; rows: unknown[][]; showTypes?: boolean;
}) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>#</th>
            {columns.map((c) => (
              <th key={c.name}>{c.name}{showTypes && c.dtype && <span className="badge">{TYPE_LABELS[c.dtype] ?? c.dtype}</span>}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <td className="muted">{i + 1}</td>
              {r.map((v, j) => (
                <td key={j} className={typeof v === "number" ? "num" : undefined}>{formatCell(v) || <span className="muted">—</span>}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Tabela simples de objetos, usada em resultados de análises. */
export function SimpleTable({ headers, rows }: { headers: string[]; rows: (string | number | null)[][] }) {
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{headers.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>{r.map((v, j) => <td key={j} className={typeof v === "number" ? "num" : undefined}>{typeof v === "number" ? formatCell(v) : (v ?? "—")}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

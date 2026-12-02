import { useState } from "react";
import { Link } from "react-router-dom";
import { Database, Trash2 } from "lucide-react";
import { ConfirmDialog, EmptyState, ErrorBanner, Spinner } from "../components/Feedback";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { datasetService } from "../services/datasetService";
import type { Dataset } from "../types";
import { errorMessage } from "../utils/errors";
import { formatDate, formatNumber } from "../utils/format";

export function DatasetsPage() {
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(() => datasetService.list(), []);
  const [target, setTarget] = useState<Dataset | null>(null);
  const [busy, setBusy] = useState(false);

  async function remove() {
    if (!target) return;
    setBusy(true);
    try {
      await datasetService.remove(target.id);
      toast.success(`"${target.name}" foi excluído.`);
      setTarget(null);
      reload();
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  }

  return (
    <>
      <div className="page-head"><div><h1>Conjuntos de dados</h1><p>Retorne a qualquer conjunto previamente importado.</p></div>
        <Link className="btn" to="/import">Importar novo</Link></div>
      {loading && !data ? <Spinner /> : error ? <ErrorBanner message={error} onRetry={reload} /> : !data?.length ? (
        <div className="card"><EmptyState title="Nenhum conjunto de dados" icon={<Database size={34} />}>Importe sua primeira planilha para começar.</EmptyState></div>
      ) : (
        <div className="card" style={{ padding: 0 }}><div className="table-wrap" style={{ border: 0 }}><table>
          <thead><tr><th>Nome</th><th>Arquivo</th><th>Registros</th><th>Colunas</th><th>Status</th><th>Importado em</th><th /></tr></thead>
          <tbody>{data.map((d) => (
            <tr key={d.id}>
              <td><Link to={d.status === "ready" ? `/datasets/${d.id}/preview` : `/import?dataset=${d.id}`}><b>{d.name}</b></Link></td>
              <td className="muted">{d.original_filename}</td><td className="num">{formatNumber(d.row_count)}</td><td className="num">{d.column_count}</td>
              <td><span className={`badge ${d.status === "ready" ? "ok" : "warn"}`}>{d.status === "ready" ? "Pronto" : "Aguardando confirmação"}</span></td>
              <td>{formatDate(d.created_at)}</td>
              <td><button className="icon-btn" aria-label={`Excluir ${d.name}`} onClick={() => setTarget(d)}><Trash2 size={17} /></button></td>
            </tr>))}</tbody></table></div></div>
      )}
      <ConfirmDialog open={!!target} danger busy={busy} title="Excluir conjunto de dados?" confirmLabel="Excluir"
        message={`"${target?.name}" será removido definitivamente, junto com o arquivo original, relatórios, análises e consultas associados.`}
        onConfirm={() => void remove()} onCancel={() => setTarget(null)} />
    </>
  );
}

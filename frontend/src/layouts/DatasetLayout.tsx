import { Link, NavLink, Outlet, useOutletContext, useParams } from "react-router-dom";
import { Download } from "lucide-react";
import { ErrorBanner, Spinner } from "../components/Feedback";
import { useToast } from "../contexts/ToastContext";
import { useAsync } from "../hooks/useAsync";
import { downloadFile } from "../services/api";
import { datasetService } from "../services/datasetService";
import type { DatasetDetail } from "../types";
import { errorMessage } from "../utils/errors";
import { formatDate, formatNumber } from "../utils/format";

export interface DatasetCtx { dataset: DatasetDetail; reload: () => void }
export const useDataset = () => useOutletContext<DatasetCtx>();

const TABS = [["preview", "Prévia"], ["quality", "Qualidade"], ["transform", "Transformação"], ["analysis", "Análises"], ["charts", "Gráficos"]];

export function DatasetLayout() {
  const { id = "" } = useParams();
  const toast = useToast();
  const { data, loading, error, reload } = useAsync(() => datasetService.get(id), [id]);

  const exportAs = (format: "csv" | "xlsx") =>
    downloadFile(`/datasets/${id}/export?format=${format}`, `dados.${format}`).catch((e) => toast.error(errorMessage(e)));

  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBanner message={error ?? "Conjunto de dados não encontrado."} onRetry={reload} />;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>{data.name}</h1>
          <p>{data.original_filename} · {formatNumber(data.row_count)} registros · {data.column_count} colunas · importado em {formatDate(data.created_at)}</p>
        </div>
        {data.status === "ready" && (
          <div className="row">
            <button className="btn btn-secondary" onClick={() => void exportAs("csv")}><Download size={16} />CSV</button>
            <button className="btn btn-secondary" onClick={() => void exportAs("xlsx")}><Download size={16} />XLSX</button>
          </div>
        )}
      </div>
      {data.status === "pending" ? (
        <div className="alert alert-warn">
          A importação deste arquivo ainda não foi confirmada. <Link to={`/import?dataset=${data.id}`}>Revisar e confirmar importação</Link>
        </div>
      ) : (
        <>
          <nav className="tabs" aria-label="Seções do conjunto de dados">
            {TABS.map(([to, label]) => <NavLink key={to} to={to}>{label}</NavLink>)}
          </nav>
          <Outlet context={{ dataset: data, reload } satisfies DatasetCtx} />
        </>
      )}
    </>
  );
}

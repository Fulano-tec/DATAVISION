import { useState } from "react";
import { DataTable } from "../components/DataTable";
import { ErrorBanner, Spinner } from "../components/Feedback";
import { useAsync } from "../hooks/useAsync";
import { useDataset } from "../layouts/DatasetLayout";
import { datasetService } from "../services/datasetService";
import { formatNumber } from "../utils/format";

const PAGE = 25;

export function PreviewPage() {
  const { dataset } = useDataset();
  const [offset, setOffset] = useState(0);
  const { data, loading, error, reload } = useAsync(() => datasetService.preview(dataset.id, offset, PAGE), [dataset.id, offset, dataset.row_count]);
  const last = Math.min(offset + PAGE, data?.total_rows ?? 0);

  return (
    <div className="card">
      <div className="row between" style={{ marginBottom: 12 }}>
        <h2>Prévia dos dados</h2>
        {data && <span className="muted small">Registros {formatNumber(offset + 1)}–{formatNumber(last)} de {formatNumber(data.total_rows)}</span>}
      </div>
      <ErrorBanner message={error} onRetry={reload} />
      {loading && !data ? <Spinner /> : data && <DataTable columns={data.columns} rows={data.rows} />}
      <div className="row" style={{ marginTop: 12 }}>
        <button className="btn btn-secondary btn-sm" disabled={offset === 0 || loading} onClick={() => setOffset(Math.max(0, offset - PAGE))}>← Anterior</button>
        <button className="btn btn-secondary btn-sm" disabled={!data || offset + PAGE >= data.total_rows || loading} onClick={() => setOffset(offset + PAGE)}>Próxima →</button>
      </div>
    </div>
  );
}

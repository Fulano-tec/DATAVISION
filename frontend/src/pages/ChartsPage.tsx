import { useState } from "react";
import { BarChart3 } from "lucide-react";
import { ChartCard } from "../components/ChartCard";
import { EmptyState, ErrorBanner, Spinner } from "../components/Feedback";
import { useAsync } from "../hooks/useAsync";
import { useDataset } from "../layouts/DatasetLayout";
import { analyticsService } from "../services/analyticsService";

type Kind = "bar" | "line" | "pie";
const KIND_LABEL: Record<Kind, string> = { bar: "Barras", line: "Linhas", pie: "Pizza" };

export function ChartsPage() {
  const { dataset } = useDataset();
  const { data, loading, error, reload } = useAsync(() => analyticsService.charts(dataset.id, 8), [dataset.id, dataset.row_count]);
  const [override, setOverride] = useState<Record<string, Kind>>({});

  if (loading && !data) return <Spinner />;
  if (error) return <ErrorBanner message={error} onRetry={reload} />;
  if (!data?.length) return (
    <div className="card"><EmptyState title="Dados insuficientes para gráficos automáticos" icon={<BarChart3 size={34} />}>
      São necessárias colunas de categoria, valores numéricos ou datas. Use a aba Análises para consultas específicas.</EmptyState></div>
  );
  return (
    <div className="grid grid-2">
      {data.map((c) => {
        const kind = override[c.id] ?? c.kind;
        return (
          <ChartCard key={c.id} title={c.title} kind={kind} data={c.data} actions={
            <select aria-label={`Tipo do gráfico ${c.title}`} style={{ width: "auto", padding: "4px 8px" }} value={kind}
              onChange={(e) => setOverride({ ...override, [c.id]: e.target.value as Kind })}>
              {(Object.keys(KIND_LABEL) as Kind[]).map((k) => <option key={k} value={k}>{KIND_LABEL[k]}</option>)}
            </select>} />
        );
      })}
    </div>
  );
}

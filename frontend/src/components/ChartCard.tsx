import { BarChart3 } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ChartPoint } from "../types";
import { formatNumber } from "../utils/format";
import { EmptyState } from "./Feedback";

export const PALETTE = ["#6366f1", "#22d3ee", "#f59e0b", "#10b981", "#ef4444", "#8b5cf6", "#06b6d4", "#84cc16", "#ec4899", "#64748b"];
const short = (s: string) => (s.length > 14 ? s.slice(0, 13) + "…" : s);

export function Chart({ kind, data }: { kind: "bar" | "line" | "pie"; data: ChartPoint[] }) {
  const clean = data.map((d) => ({ label: d.label, value: d.value ?? 0 }));
  if (clean.length === 0) return <EmptyState title="Sem dados suficientes" icon={<BarChart3 size={30} />}>Não há valores para exibir neste gráfico.</EmptyState>;
  return (
    <div style={{ width: "100%", height: 300 }} data-testid="chart">
      <ResponsiveContainer>
        {kind === "pie" ? (
          <PieChart>
            <Pie data={clean} dataKey="value" nameKey="label" outerRadius={100} label={(e) => short(String(e.name))}>
              {clean.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}
            </Pie>
            <Tooltip formatter={(v: number) => formatNumber(v)} /><Legend />
          </PieChart>
        ) : kind === "line" ? (
          <LineChart data={clean} margin={{ left: 4, right: 12, top: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="label" tickFormatter={short} fontSize={12} /><YAxis fontSize={12} tickFormatter={(v: number) => formatNumber(v)} width={64} />
            <Tooltip formatter={(v: number) => formatNumber(v)} />
            <Line type="monotone" dataKey="value" stroke="#6366f1" strokeWidth={2.5} dot={clean.length < 40} />
          </LineChart>
        ) : (
          <BarChart data={clean} margin={{ left: 4, right: 12, top: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="label" tickFormatter={short} fontSize={12} interval={0} angle={clean.length > 6 ? -25 : 0} textAnchor={clean.length > 6 ? "end" : "middle"} height={clean.length > 6 ? 70 : 30} />
            <YAxis fontSize={12} tickFormatter={(v: number) => formatNumber(v)} width={64} />
            <Tooltip formatter={(v: number) => formatNumber(v)} />
            <Bar dataKey="value" radius={[5, 5, 0, 0]}>{clean.map((_, i) => <Cell key={i} fill={PALETTE[i % PALETTE.length]} />)}</Bar>
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}

export function ChartCard({ title, kind, data, actions }: {
  title: string; kind: "bar" | "line" | "pie"; data: ChartPoint[]; actions?: React.ReactNode;
}) {
  return (
    <div className="card">
      <div className="row between" style={{ marginBottom: 8 }}><h3>{title}</h3>{actions}</div>
      <Chart kind={kind} data={data} />
    </div>
  );
}

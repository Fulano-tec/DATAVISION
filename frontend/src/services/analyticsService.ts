import type { Analysis, AnalysisSuggestion, ChartSpec, Dashboard } from "../types";
import { api } from "./api";

export const analyticsService = {
  dashboard: (datasetId?: string) =>
    api.get<Dashboard>("/analytics/dashboard", { params: datasetId ? { dataset_id: datasetId } : {} }).then((r) => r.data),
  suggestions: (id: string) => api.get<AnalysisSuggestion[]>(`/analytics/${id}/suggestions`).then((r) => r.data),
  charts: (id: string, max = 8) => api.get<ChartSpec[]>(`/analytics/${id}/charts`, { params: { max_charts: max } }).then((r) => r.data),
  run: (id: string, kind: string, params: Record<string, unknown>) =>
    api.post<Analysis>(`/analytics/${id}/run`, { kind, params }).then((r) => r.data),
  history: (id: string) => api.get<Analysis[]>(`/analytics/${id}/history`).then((r) => r.data),
};

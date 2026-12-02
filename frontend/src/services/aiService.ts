import type { AIQuery, AIStatus } from "../types";
import { api } from "./api";

export const aiService = {
  status: () => api.get<AIStatus>("/ai/status").then((r) => r.data),
  query: (dataset_id: string, question: string, mode: "auto" | "deterministic" | "ai") =>
    api.post<AIQuery>("/ai/query", { dataset_id, question, mode }).then((r) => r.data),
  history: (datasetId?: string) =>
    api.get<AIQuery[]>("/ai/history", { params: datasetId ? { dataset_id: datasetId } : {} }).then((r) => r.data),
};

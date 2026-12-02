import { useEffect, useRef, useState, type DragEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { UploadCloud } from "lucide-react";
import { DataTable } from "../components/DataTable";
import { ConfirmDialog, ErrorBanner, Spinner } from "../components/Feedback";
import { useToast } from "../contexts/ToastContext";
import { datasetService } from "../services/datasetService";
import type { ColumnType, DatasetDetail, Preview } from "../types";
import { errorMessage } from "../utils/errors";
import { formatNumber, TYPE_LABELS } from "../utils/format";

export function ImportPage() {
  const [params] = useSearchParams();
  const resumeId = params.get("dataset");
  const navigate = useNavigate();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dataset, setDataset] = useState<DatasetDetail | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [notes, setNotes] = useState<string[]>([]);
  const [types, setTypes] = useState<Record<string, ColumnType>>({});
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [loadingResume, setLoadingResume] = useState(!!resumeId);

  useEffect(() => {
    if (!resumeId) return;
    Promise.all([datasetService.get(resumeId), datasetService.preview(resumeId, 0, 50)])
      .then(([d, p]) => { setDataset(d); setPreview(p); setName(d.name); })
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setLoadingResume(false));
  }, [resumeId]);

  const pick = (f: File | undefined) => {
    setError(null);
    if (!f) return;
    if (!/\.(csv|xlsx)$/i.test(f.name)) return setError("Formato não suportado. Envie um arquivo .csv ou .xlsx.");
    setFile(f);
    if (!name) setName(f.name.replace(/\.[^.]+$/, ""));
  };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); };

  async function upload() {
    if (!file) return;
    setBusy(true); setError(null);
    try {
      const r = await datasetService.upload(file, name);
      setDataset(r.dataset); setPreview(r.preview); setNotes(r.header_notes); setName(r.dataset.name);
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }

  async function confirm() {
    if (!dataset) return;
    setBusy(true); setError(null);
    try {
      await datasetService.confirm(dataset.id, { name: name.trim() || undefined, column_types: types });
      toast.success("Importação confirmada. Veja o relatório de qualidade.");
      navigate(`/datasets/${dataset.id}/quality`);
    } catch (e) { setError(errorMessage(e)); } finally { setBusy(false); }
  }

  async function cancelImport() {
    if (!dataset) return;
    setBusy(true);
    try {
      await datasetService.remove(dataset.id);
      toast.success("Importação cancelada e arquivo removido.");
      setDataset(null); setPreview(null); setFile(null); setTypes({}); setConfirmCancel(false);
      navigate("/import", { replace: true });
    } catch (e) { toast.error(errorMessage(e)); } finally { setBusy(false); }
  }

  if (loadingResume) return <Spinner />;

  return (
    <>
      <div className="page-head"><div><h1>Importar dados</h1><p>Envie um arquivo CSV ou XLSX, revise a prévia e confirme o processamento.</p></div></div>
      <ErrorBanner message={error} />

      {!dataset || !preview ? (
        <div className="card" style={{ marginTop: 14 }}>
          <div className={`drop ${over ? "over" : ""}`} onClick={() => fileRef.current?.click()}
            onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={onDrop}
            role="button" tabIndex={0} onKeyDown={(e) => e.key === "Enter" && fileRef.current?.click()} aria-label="Selecionar arquivo">
            <UploadCloud size={42} />
            <h3 style={{ marginTop: 8 }}>{file ? file.name : "Arraste um arquivo aqui ou clique para selecionar"}</h3>
            <p className="muted small">{file ? `${(file.size / 1024).toFixed(1)} KB` : "Formatos aceitos: .csv e .xlsx"}</p>
            <input ref={fileRef} type="file" accept=".csv,.xlsx" hidden onChange={(e) => pick(e.target.files?.[0])} />
          </div>
          <div className="field" style={{ marginTop: 16 }}><label htmlFor="dsname">Nome do conjunto (opcional)</label>
            <input id="dsname" type="text" maxLength={150} value={name} onChange={(e) => setName(e.target.value)} /></div>
          <button className="btn" disabled={!file || busy} onClick={() => void upload()}>{busy ? "Enviando e analisando…" : "Enviar e analisar"}</button>
        </div>
      ) : (
        <div className="stack" style={{ marginTop: 14 }}>
          <div className="card">
            <h2>Revisão da importação</h2>
            <p className="muted">{dataset.original_filename} · {formatNumber(dataset.row_count)} registros · {dataset.column_count} colunas</p>
            {notes.map((n, i) => <div key={i} className="alert alert-warn" style={{ marginTop: 8 }}>{n}</div>)}
            <div className="field" style={{ marginTop: 14, maxWidth: 420 }}><label htmlFor="n2">Nome do conjunto</label>
              <input id="n2" type="text" maxLength={150} value={name} onChange={(e) => setName(e.target.value)} /></div>
          </div>
          <div className="card">
            <h2>Colunas e tipos detectados</h2>
            <p className="muted small" style={{ marginBottom: 10 }}>Os tipos foram inferidos automaticamente. Ajuste se necessário; valores incompatíveis com o tipo viram ausentes e serão reportados.</p>
            <div className="form-grid">
              {dataset.columns.map((c) => (
                <div key={c.name}><label htmlFor={`t-${c.name}`}>{c.name} <span className="muted">({c.null_count} vazios)</span></label>
                  <select id={`t-${c.name}`} value={types[c.name] ?? c.dtype} onChange={(e) => setTypes({ ...types, [c.name]: e.target.value as ColumnType })}>
                    {Object.entries(TYPE_LABELS).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
                  </select></div>
              ))}
            </div>
          </div>
          <div className="card"><h2>Prévia dos dados</h2>
            <p className="muted small" style={{ marginBottom: 10 }}>Primeiros {preview.rows.length} de {formatNumber(preview.total_rows)} registros (valores originais, antes da conversão de tipos).</p>
            <DataTable columns={preview.columns} rows={preview.rows} showTypes={false} /></div>
          <div className="row">
            <button className="btn" disabled={busy} onClick={() => void confirm()}>{busy ? "Processando…" : "Confirmar importação"}</button>
            <button className="btn btn-secondary" disabled={busy} onClick={() => setConfirmCancel(true)}>Cancelar</button>
          </div>
        </div>
      )}
      <ConfirmDialog open={confirmCancel} title="Cancelar importação?" danger confirmLabel="Cancelar importação" busy={busy}
        message="O arquivo enviado será removido do servidor." onConfirm={() => void cancelImport()} onCancel={() => setConfirmCancel(false)} />
    </>
  );
}

import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError } from "../api";
import type { DocumentInfo, IngestResponse } from "../types";

export default function DocUpload() {
  const [docs, setDocs] = useState<DocumentInfo[]>([]);
  const [sourceFile, setSourceFile] = useState("");
  const [text, setText] = useState("");
  const [pdfFile, setPdfFile] = useState<File | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function loadDocs() {
    try {
      setDocs(await api.get<DocumentInfo[]>("/documents"));
    } catch {
      /* ignore — health of this list isn't critical to the page */
    }
  }

  useEffect(() => {
    void loadDocs();
  }, []);

  async function onFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    if (!sourceFile) setSourceFile(file.name);

    if (file.name.toLowerCase().endsWith(".pdf") || file.type === "application/pdf") {
      setPdfFile(file);
      setText("");
    } else {
      setPdfFile(null);
      setText(await file.text());
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setStatus(null);
    setBusy(true);
    try {
      const name = sourceFile.trim() || (pdfFile ? pdfFile.name : "untitled.txt");
      let res: IngestResponse;
      if (pdfFile) {
        const form = new FormData();
        form.append("file", pdfFile);
        form.append("source_file", name);
        res = await api.postFile<IngestResponse>("/documents/upload", form);
      } else {
        res = await api.post<IngestResponse>("/documents/ingest", { text, source_file: name });
      }
      setStatus(`${res.message} — ${res.chunks_stored} chunks, ${res.tokens_embedded} tokens embedded`);
      setText("");
      setPdfFile(null);
      setSourceFile("");
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Ingestion failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(name: string) {
    try {
      await api.delete(`/documents/${encodeURIComponent(name)}`);
      await loadDocs();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    }
  }

  return (
    <div className="doc-upload">
      <h2>Documents</h2>
      <form onSubmit={onSubmit}>
        <label>
          Source name
          <input value={sourceFile} onChange={(e) => setSourceFile(e.target.value)} placeholder="handbook.md" />
        </label>
        <label>
          Upload a PDF, text or markdown file
          <input type="file" accept=".txt,.md,.markdown,.pdf,application/pdf" onChange={onFileChange} />
        </label>
        {pdfFile && <p className="hint">PDF selected: {pdfFile.name} (parsed on the server)</p>}
        <label>
          Or paste text directly
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={6} placeholder="Paste document text…" />
        </label>
        {error && <p className="error">{error}</p>}
        {status && <p className="status">{status}</p>}
        <button type="submit" disabled={busy || (!text.trim() && !pdfFile)}>{busy ? "Ingesting…" : "Ingest"}</button>
      </form>

      <ul className="doc-list">
        {docs.map((d) => (
          <li key={d.source_file}>
            <span>{d.source_file}</span>
            <span className="chunk-count">{d.chunks} chunks</span>
            <button className="link-button" onClick={() => onDelete(d.source_file)}>remove</button>
          </li>
        ))}
        {docs.length === 0 && <li className="empty">No documents ingested yet.</li>}
      </ul>
    </div>
  );
}

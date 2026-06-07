import { useState } from "react";
import { api, ApiError } from "./api";
import { useAuth } from "./auth/AuthContext";
import AnswerCard from "./components/AnswerCard";
import DocUpload from "./components/DocUpload";
import ExampleQueries from "./components/ExampleQueries";
import SearchBox from "./components/SearchBox";
import type { QueryResponse } from "./types";

export default function Workspace() {
  const { me, logout } = useAuth();
  const [result, setResult] = useState<QueryResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lastQuestion, setLastQuestion] = useState<string | null>(null);

  async function onAsk(question: string) {
    setBusy(true);
    setError(null);
    setLastQuestion(question);
    try {
      setResult(await api.post<QueryResponse>("/query", { question }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Query failed");
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="workspace">
      <header className="workspace-header">
        <div>
          <h1>{me?.tenant_name}</h1>
          <p className="hint">{me?.email} · {me?.role} · workspace “{me?.tenant_slug}”</p>
        </div>
        <button className="link-button" onClick={logout}>Sign out</button>
      </header>

      <section className="search-section">
        <h2>Ask your documents</h2>
        <ExampleQueries onPick={onAsk} busy={busy} />
        <SearchBox onAsk={onAsk} busy={busy} />
        {lastQuestion && !busy && <p className="last-question">“{lastQuestion}”</p>}
        {error && <p className="error">{error}</p>}
        {result && <AnswerCard result={result} />}
      </section>

      <section className="upload-section">
        <DocUpload />
      </section>
    </div>
  );
}

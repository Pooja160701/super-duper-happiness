import { useCallback, useEffect, useState } from "react";
import {
  ShieldCheck, Search, FileText, UploadCloud, Activity, Sparkles,
  ArrowUpRight, ClipboardList, RefreshCw, CheckCircle2, XCircle,
  Download, ZoomIn, ZoomOut, ChevronLeft, ChevronRight, Eye, X
} from "lucide-react";

const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

type Page = "overview" | "knowledge" | "governance";

type Doc = {
  id: string;
  title: string;
  created_at: string;
};

type AuditEvent = {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  request_id: string;
  occurred_at: string;
  metadata: Record<string, unknown>;
};

type Approval = {
  id: string;
  decision: string;
  rationale: string;
  created_at: string;
};

type DocVersion = {
  id: string;
  version: number;
  sha256: string;
  pages: number;
  created_at: string;
  chunks?: number;
  extractors?: string[];
  original_filename?: string;
  mime_type?: string;
};

type VersionDiff = {
  document: string;
  from_version: number;
  to_version: number;
  change_count: number;
  changes: Array<{
    change_type: "added" | "removed" | "modified";
    from_page: number | null;
    to_page: number | null;
    before: string | null;
    after: string | null;
  }>;
  truncated: boolean;
  limitations: string[];
};

export default function App() {
  const [page, setPage] = useState<Page>("overview");
  const [token] = useState(
    localStorage.getItem("rs_token") || "local-dev-token-change-me"
  );

  const [question, setQuestion] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [answer, setAnswer] = useState<any>(null);
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [selectedDocId, setSelectedDocId] = useState("");
  const [versions, setVersions] = useState<DocVersion[]>([]);
  const [fromVersion, setFromVersion] = useState("");
  const [toVersion, setToVersion] = useState("");
  const [versionDiff, setVersionDiff] = useState<VersionDiff | null>(null);
  const [viewerUrl, setViewerUrl] = useState("");
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [viewerVersionId, setViewerVersionId] = useState("");
  const [viewerPage, setViewerPage] = useState(1);
  const [viewerZoom, setViewerZoom] = useState(100);
  const [viewerLoading, setViewerLoading] = useState(false);
  const [viewerError, setViewerError] = useState("");
  const [status, setStatus] = useState("Connecting");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const headers = { Authorization: `Bearer ${token}` };

  const refresh = useCallback(async () => {
    try {
      const [health, documents] = await Promise.all([
        fetch(`${API}/health/ready`),
        fetch(`${API}/v1/documents`, { headers })
      ]);

      setStatus(health.ok ? "Operational" : "API unavailable");

      if (!documents.ok) {
        throw new Error("Could not load documents");
      }

      setDocs(await documents.json());
    } catch (err) {
      setStatus("API unavailable");
      setError(String(err));
    }
  }, [token]);

  const refreshGovernance = useCallback(async () => {
    try {
      const [auditResponse, approvalResponse] = await Promise.all([
        fetch(`${API}/v1/audit-events?limit=100`, { headers }),
        fetch(`${API}/v1/approvals?limit=100`, { headers })
      ]);

      if (!auditResponse.ok) {
        throw new Error("Could not load audit events");
      }

      if (!approvalResponse.ok) {
        throw new Error("Could not load approvals");
      }

      setEvents(await auditResponse.json());
      setApprovals(await approvalResponse.json());
      setError("");
    } catch (err) {
      setError(String(err));
    }
  }, [token]);

  useEffect(() => {
    localStorage.setItem("rs_token", token);
    void refresh();
  }, [token, refresh]);

  useEffect(() => {
    if (page === "governance") {
      void refreshGovernance();
    }
  }, [page, refreshGovernance]);

  useEffect(() => {
    if (!selectedDocId && docs.length > 0) {
      setSelectedDocId(docs[0].id);
    }
  }, [docs, selectedDocId]);

  useEffect(() => {
    if (page !== "knowledge" || !selectedDocId) return;
    let active = true;
    setVersions([]);
    setVersionDiff(null);
    fetch(`${API}/v1/documents/${selectedDocId}/versions`, { headers })
      .then(async (response) => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Could not load document versions");
        if (active) {
          setVersions(data);
          setFromVersion(data.length >= 2 ? String(data[0].version) : "");
          setToVersion(data.length >= 2 ? String(data[data.length - 1].version) : "");
        }
      })
      .catch((err) => {
        if (active) setError(String(err));
      });
    return () => { active = false; };
  }, [page, selectedDocId, token]);

  useEffect(() => {
    return () => {
      if (viewerUrl) URL.revokeObjectURL(viewerUrl);
    };
  }, [viewerUrl]);

  async function openDocument(doc: Doc) {
    setSelectedDocId(doc.id);
    setInspectorOpen(true);
    setViewerLoading(true);
    setViewerError("");
    setViewerPage(1);
    setViewerZoom(100);
    try {
      const versionResponse = await fetch(`${API}/v1/documents/${doc.id}/versions`, { headers });
      const versionData: DocVersion[] = await versionResponse.json();
      if (!versionResponse.ok) throw new Error((versionData as any).detail || "Could not load document details");
      if (!versionData.length) throw new Error("No indexed versions are available for this document");
      const latest = [...versionData].sort((a, b) => b.version - a.version)[0];
      const contentResponse = await fetch(
        `${API}/v1/documents/${doc.id}/content?version_id=${encodeURIComponent(latest.id)}`,
        { headers }
      );
      if (!contentResponse.ok) {
        const body = await contentResponse.json().catch(() => ({}));
        throw new Error(body.detail || "Could not retrieve this PDF");
      }
      const blob = await contentResponse.blob();
      if (blob.type && blob.type !== "application/pdf") throw new Error("The server did not return a PDF file");
      const nextUrl = URL.createObjectURL(blob);
      setViewerUrl((previous) => { if (previous) URL.revokeObjectURL(previous); return nextUrl; });
      setViewerVersionId(latest.id);
      setVersions(versionData);
      setFromVersion(versionData.length >= 2 ? String(versionData[0].version) : "");
      setToVersion(versionData.length >= 2 ? String(versionData[versionData.length - 1].version) : "");
    } catch (err) {
      setViewerError(String(err));
      setViewerUrl("");
    } finally {
      setViewerLoading(false);
    }
  }

  async function downloadDocument() {
    if (!selectedDocId || !viewerVersionId) return;
    try {
      const response = await fetch(
        `${API}/v1/documents/${selectedDocId}/content?version_id=${encodeURIComponent(viewerVersionId)}&download=true`,
        { headers }
      );
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new Error(body.detail || "Download failed");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = versions.find((v) => v.id === viewerVersionId)?.original_filename || docs.find((d) => d.id === selectedDocId)?.title || "document.pdf";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setViewerError(String(err));
    }
  }

  async function ask(e: React.FormEvent) {
    e.preventDefault();

    if (!question.trim()) return;

    setBusy(true);
    setAnswer(null);
    setError("");

    try {
      const response = await fetch(`${API}/v1/answers`, {
        method: "POST",
        headers: {
          ...headers,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ question })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Request failed");
      }

      setAnswer(data);
    } catch (err) {
      setAnswer({ answer: String(err) });
    } finally {
      setBusy(false);
    }
  }

  async function searchDocuments(e: React.FormEvent) {
    e.preventDefault();

    if (!searchQuery.trim()) return;

    setBusy(true);
    setError("");
    setSearchResults([]);

    try {
      const response = await fetch(`${API}/v1/search`, {
        method: "POST",
        headers: {
          ...headers,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          query: searchQuery,
          limit: 12
        })
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Search failed");
      }

      setSearchResults(data.results || []);

      if (!data.results?.length) {
        setError("No matching passages found. Try different keywords.");
      }
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function upload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];

    if (!file) return;

    setBusy(true);
    setError("");

    try {
      const form = new FormData();
      form.append("file", file);

      const response = await fetch(`${API}/v1/documents`, {
        method: "POST",
        headers,
        body: form
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Upload failed");
      }

      await refresh();

      alert(
        data.duplicate
          ? `${data.title} is already stored.`
          : `Indexed ${data.title} · ${data.chunks_created} chunks · ${data.pages} pages`
      );
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
      e.target.value = "";
    }
  }

  async function compareVersions(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedDocId || !fromVersion || !toVersion) return;
    setBusy(true);
    setError("");
    setVersionDiff(null);
    try {
      const params = new URLSearchParams({
        from_version: fromVersion,
        to_version: toVersion
      });
      const response = await fetch(
        `${API}/v1/documents/${selectedDocId}/compare?${params.toString()}`,
        { headers }
      );
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Version comparison failed");
      setVersionDiff(data);
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  async function decideApproval(
    id: string,
    decision: "approved" | "rejected"
  ) {
    setBusy(true);
    setError("");

    try {
      const response = await fetch(
        `${API}/v1/approvals/${id}/decision?decision=${decision}`,
        {
          method: "POST",
          headers
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Could not update approval");
      }

      await refreshGovernance();
    } catch (err) {
      setError(String(err));
    } finally {
      setBusy(false);
    }
  }

  const navItems: {
    id: Page;
    label: string;
    icon: any;
  }[] = [
      { id: "overview", label: "Overview", icon: Activity },
      { id: "knowledge", label: "Knowledge base", icon: FileText },
      { id: "governance", label: "Governance & audit", icon: ShieldCheck }
    ];

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="logo">P</div>
          <div>
            <b>Pooja</b>
            <small>REGULASENSE</small>
          </div>
        </div>

        <nav aria-label="Main navigation">
          {navItems.map((item) => {
            const Icon = item.icon;

            return (
              <button
                type="button"
                key={item.id}
                className={`nav ${page === item.id ? "active" : ""}`}
                aria-current={page === item.id ? "page" : undefined}
                onClick={() => {
                  setPage(item.id);
                  setError("");
                }}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="side-bottom">
          <ShieldCheck size={17} />
          Evidence-first AI
          <br />
          <small>Human decisions stay human.</small>
        </div>
      </aside>

      <main>
        <header>
          <div>
            <span className="eyebrow">ENTERPRISE INTELLIGENCE</span>

            <h1>
              {page === "overview"
                ? "Regulatory command center"
                : page === "knowledge"
                  ? "Knowledge base"
                  : "Governance & audit"}
            </h1>

            <p>
              {page === "overview"
                ? "Monitor knowledge. Find evidence. Make informed decisions."
                : page === "knowledge"
                  ? "Manage source documents and search indexed regulatory evidence."
                  : "Review approval decisions and trace activity across your workspace."}
            </p>
          </div>

          <div className="status">
            <i />
            {status}
          </div>
        </header>

        {error && (
          <div className="error-banner" role="alert">
            {error}
          </div>
        )}

        {page === "overview" && (
          <>
            <section className="metrics">
              <div className="metric">
                <span>Workspace</span>
                <strong>Pooja</strong>
                <small>Private organization context</small>
              </div>

              <div className="metric">
                <span>Indexed documents</span>
                <strong>{docs.length}</strong>
                <small>Available to authorized members</small>
              </div>

              <div className="metric">
                <span>AI governance</span>
                <strong>Human-led</strong>
                <small>Approval required for actions</small>
              </div>
            </section>

            <section className="hero">
              <div>
                <span className="pill">
                  <Sparkles size={13} />
                  INTELLIGENCE WORKSPACE
                </span>

                <h2>
                  Ask your regulatory
                  <br />
                  knowledge base.
                </h2>

                <p>
                  Answers are grounded in indexed source material,
                  with version and page-level citations.
                </p>
              </div>

              <div className="hero-art">
                <div className="orb">RS</div>
                <div className="orbit o1" />
                <div className="orbit o2" />
              </div>
            </section>

            <section className="search-card">
              <div className="section-head">
                <div>
                  <span className="eyebrow">RESEARCH ASSISTANT</span>
                  <h3>Ask a question</h3>
                </div>
                <Search size={20} />
              </div>

              <form onSubmit={ask}>
                <textarea
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Example: What retention obligations are described in the uploaded policy?"
                />

                <button disabled={busy}>
                  {busy ? "Working..." : "Generate evidence-backed answer"}
                  <ArrowUpRight size={16} />
                </button>
              </form>

              {answer && (
                <div className="answer">
                  <h4>Research response</h4>
                  <p>{answer.answer}</p>
                  {(answer.retrieval_method || answer.semantic_vector_search !== undefined) && (
                    <div className="result-meta">
                      <span>
                        Retrieval:{" "}
                        {answer.retrieval_method === "hybrid_rrf"
                          ? "Hybrid (lexical + semantic)"
                          : answer.retrieval_method || "Not reported"}
                      </span>

                      <span>
                        Semantic search:{" "}
                        {answer.semantic_vector_search === true
                          ? "Active"
                          : answer.semantic_vector_search === false
                            ? "Inactive"
                            : "Not reported"}
                      </span>

                      {answer.evidence_count !== undefined && (
                        <span>Evidence passages: {answer.evidence_count}</span>
                      )}
                    </div>
                  )}

                  {answer.citations?.length > 0 && (
                    <>
                      <h4>Evidence sources</h4>

                      {answer.citations.map((c: any) => (
                        <div className="citation" key={c.chunk_id}>
                          <b>{c.label} · {c.document}</b>
                          <span>
                            Version {c.version} · Page {c.page}{c.page_end && c.page_end !== c.page ? `–${c.page_end}` : ""}
                          </span>
                        </div>
                      ))}
                    </>
                  )}

                  <small>
                    AI output is research assistance, not a legal
                    determination. Human review required.
                  </small>
                </div>
              )}
            </section>

            <section className="bottom-grid">
              <div className="panel">
                <div className="section-head">
                  <div>
                    <span className="eyebrow">KNOWLEDGE REPOSITORY</span>
                    <h3>Source documents</h3>
                  </div>

                  <label className="upload">
                    <UploadCloud size={16} />
                    Add PDF
                    <input
                      type="file"
                      accept="application/pdf,.pdf"
                      onChange={upload}
                      disabled={busy}
                    />
                  </label>
                </div>

                {docs.length > 0 ? (
                  docs.map((d) => (
                    <div className="doc" key={d.id}>
                      <FileText size={18} />
                      <div>
                        <b>{d.title}</b>
                        <small>
                          {new Date(d.created_at).toLocaleString()}
                        </small>
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="empty">
                    No documents uploaded yet.
                  </div>
                )}
              </div>

              <div className="panel governance">
                <span className="eyebrow">TRUST & CONTROL</span>
                <h3>Designed for accountable AI</h3>

                <div>
                  <ShieldCheck />
                  Tenant-scoped access controls
                </div>

                <div>
                  <FileText />
                  Source and version traceability
                </div>

                <div>
                  <Activity />
                  Request and audit events
                </div>

                <div>
                  <Sparkles />
                  Evidence-bounded AI responses
                </div>

                <small>
                  Authorization is enforced by backend policy,
                  never by the model.
                </small>
              </div>
            </section>
          </>
        )}

        {page === "knowledge" && (
          <section className="panel page-panel">
            <div className="section-head">
              <div>
                <span className="eyebrow">DOCUMENT LIBRARY</span>
                <h3>Indexed source documents ({docs.length})</h3>
              </div>

              <label className="upload">
                <UploadCloud size={16} />
                Upload PDF
                <input
                  type="file"
                  accept="application/pdf,.pdf"
                  onChange={upload}
                  disabled={busy}
                />
              </label>
            </div>

            <div className="document-list">
              {docs.length > 0 ? (
                docs.map((d) => (
                  <button
                    type="button"
                    className={`doc document-row document-open ${selectedDocId === d.id ? "selected" : ""}`}
                    key={d.id}
                    onClick={() => void openDocument(d)}
                    aria-label={`Open ${d.title}`}
                  >
                    <FileText size={18} />
                    <div>
                      <b>{d.title}</b>
                      <small>{new Date(d.created_at).toLocaleString()}</small>
                    </div>
                    <span><Eye size={15} /> Open PDF</span>
                  </button>
                ))
              ) : (
                <div className="empty">
                  No documents yet. Upload an approved PDF to start
                  building your knowledge base.
                </div>
              )}
            </div>

            {selectedDocId && inspectorOpen && (
              <section className="panel document-inspector" aria-label="Document viewer and indexed details">
                <div className="section-head">
                  <div>
                    <span className="eyebrow">DOCUMENT INSPECTOR</span>
                    <h3>{docs.find((d) => d.id === selectedDocId)?.title || "Selected document"}</h3>
                    <small className="muted">Tenant-authorized PDF preview and indexed version metadata</small>
                  </div>
                  <button type="button" className="secondary" onClick={() => { setInspectorOpen(false); setViewerUrl(""); setViewerVersionId(""); }} aria-label="Close document viewer"><X size={16} /> Close</button>
                </div>
                {viewerLoading && <div className="empty">Loading secured PDF and version details…</div>}
                {viewerError && <div className="error-banner" role="alert">{viewerError}</div>}
                {viewerUrl && (
                  <>
                    <div className="pdf-toolbar">
                      <div className="pdf-page-controls">
                        <button type="button" className="secondary" onClick={() => setViewerPage((n) => Math.max(1, n - 1))} disabled={viewerPage <= 1}><ChevronLeft size={15} /> Previous</button>
                        <label>Page <input aria-label="PDF page number" type="number" min="1" max={versions.find((v) => v.id === viewerVersionId)?.pages || 1} value={viewerPage} onChange={(e) => setViewerPage(Math.max(1, Math.min(Number(e.target.value) || 1, versions.find((v) => v.id === viewerVersionId)?.pages || 1)))} /></label>
                        <span>of {versions.find((v) => v.id === viewerVersionId)?.pages || "—"}</span>
                        <button type="button" className="secondary" onClick={() => setViewerPage((n) => Math.min(versions.find((v) => v.id === viewerVersionId)?.pages || n, n + 1))} disabled={viewerPage >= (versions.find((v) => v.id === viewerVersionId)?.pages || 1)}>Next <ChevronRight size={15} /></button>
                      </div>
                      <div className="pdf-zoom-controls">
                        <button type="button" className="secondary icon-button" onClick={() => setViewerZoom((n) => Math.max(50, n - 10))} aria-label="Zoom out" disabled={viewerZoom <= 50}><ZoomOut size={15} /></button>
                        <span>{viewerZoom}%</span>
                        <button type="button" className="secondary icon-button" onClick={() => setViewerZoom((n) => Math.min(200, n + 10))} aria-label="Zoom in" disabled={viewerZoom >= 200}><ZoomIn size={15} /></button>
                        <button type="button" onClick={() => void downloadDocument()}><Download size={15} /> Download PDF</button>
                      </div>
                    </div>
                    <iframe
                      key={`${viewerUrl}-${viewerPage}-${viewerZoom}`}
                      className="pdf-frame"
                      title={`PDF preview: ${docs.find((d) => d.id === selectedDocId)?.title || "document"}`}
                      src={`${viewerUrl}#page=${viewerPage}&zoom=${viewerZoom}`}
                    />
                  </>
                )}
                {versions.length > 0 && (
                  <div className="indexed-version-details">
                    <h4>Indexed version details</h4>
                    <div className="version-detail-grid">
                      {versions.map((v) => (
                        <article className={`version-detail ${v.id === viewerVersionId ? "current" : ""}`} key={v.id}>
                          <div><b>Version {v.version}</b>{v.id === viewerVersionId && <span className="current-label">Previewing</span>}</div>
                          <p>{v.pages} pages · {v.chunks ?? "—"} indexed chunks</p>
                          <p>Extractor: {(v.extractors || []).join(", ") || "Not recorded"}</p>
                          <small>SHA-256: {v.sha256}</small>
                          <small>Indexed: {new Date(v.created_at).toLocaleString()}</small>
                        </article>
                      ))}
                    </div>
                  </div>
                )}
              </section>
            )}

            <div className="panel" style={{ marginTop: 24 }}>
              <div className="section-head">
                <div>
                  <span className="eyebrow">DOCUMENT CHANGE INTELLIGENCE</span>
                  <h3>Compare document versions</h3>
                </div>
                <Activity size={20} />
              </div>

              {docs.length > 0 ? (
                <>
                  <label className="field-label" htmlFor="compare-document">Document</label>
                  <select
                    id="compare-document"
                    value={selectedDocId}
                    onChange={(e) => setSelectedDocId(e.target.value)}
                  >
                    {docs.map((d) => (
                      <option key={d.id} value={d.id}>{d.title}</option>
                    ))}
                  </select>

                  {versions.length >= 2 ? (
                    <form onSubmit={compareVersions} className="version-compare-form">
                      <label>
                        From version
                        <select value={fromVersion} onChange={(e) => setFromVersion(e.target.value)}>
                          {versions.map((v) => (
                            <option key={v.id} value={v.version}>Version {v.version} · {v.pages} pages</option>
                          ))}
                        </select>
                      </label>
                      <label>
                        To version
                        <select value={toVersion} onChange={(e) => setToVersion(e.target.value)}>
                          {versions.map((v) => (
                            <option key={v.id} value={v.version}>Version {v.version} · {v.pages} pages</option>
                          ))}
                        </select>
                      </label>
                      <button disabled={busy || fromVersion === toVersion}>
                        {busy ? "Comparing..." : "Compare versions"}
                        <ArrowUpRight size={16} />
                      </button>
                    </form>
                  ) : (
                    <div className="empty">
                      This document has {versions.length} indexed version. Upload an updated PDF
                      using the same filename to create another version before comparing.
                    </div>
                  )}

                  {versionDiff && (
                    <div className="version-diff-results">
                      <h4>{versionDiff.document}: Version {versionDiff.from_version} → Version {versionDiff.to_version}</h4>
                      <p>{versionDiff.change_count} text changes detected{versionDiff.truncated ? " (showing first 100)" : ""}.</p>
                      {versionDiff.changes.length > 0 ? versionDiff.changes.map((change, index) => (
                        <article className="result" key={`${change.change_type}-${index}`}>
                          <div className="result-meta">
                            <b>{change.change_type.toUpperCase()}</b>
                            <span>
                              {change.from_page ? `From page ${change.from_page}` : ""}
                              {change.from_page && change.to_page ? " · " : ""}
                              {change.to_page ? `To page ${change.to_page}` : ""}
                            </span>
                          </div>
                          {change.before && <p><b>Previous:</b> {change.before}</p>}
                          {change.after && <p><b>Updated:</b> {change.after}</p>}
                        </article>
                      )) : <div className="empty">No extracted text differences were detected.</div>}
                      <small>{versionDiff.limitations.join(" ")}</small>
                    </div>
                  )}
                </>
              ) : (
                <div className="empty">Upload a document to begin version tracking.</div>
              )}
            </div>

            <div className="search-card inner-search">
              <div className="section-head">
                <div>
                  <span className="eyebrow">FULL-TEXT RETRIEVAL</span>
                  <h3>Search document contents</h3>
                </div>
                <Search size={20} />
              </div>

              <form onSubmit={searchDocuments}>
                <textarea
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search with key terms, for example: annual return filing deadline"
                />

                <button disabled={busy}>
                  {busy ? "Searching..." : "Search indexed passages"}
                  <Search size={16} />
                </button>
              </form>

              {searchResults.map((r, i) => (
                <article className="result" key={r.chunk_id}>
                  <div className="result-meta">
                    <b>{r.title}</b>
                    <span>Page {r.page} · Match {i + 1}</span>
                  </div>
                  <p>{r.content}</p>
                </article>
              ))}
            </div>
          </section>
        )}

        {page === "governance" && (
          <section className="page-panel">
            <div className="section-head">
              <div>
                <span className="eyebrow">HUMAN-IN-THE-LOOP CONTROL</span>
                <h3>Approval requests</h3>
              </div>

              <button
                type="button"
                className="secondary"
                onClick={refreshGovernance}
              >
                <RefreshCw size={15} />
                Refresh
              </button>
            </div>

            <div className="panel">
              {approvals.length > 0 ? (
                approvals.map((a) => (
                  <div className="approval-row" key={a.id}>
                    <div>
                      <b>{a.rationale || "Approval request"}</b>
                      <small>
                        {a.id} ·{" "}
                        {a.created_at
                          ? new Date(a.created_at).toLocaleString()
                          : "Date unavailable"}
                      </small>
                    </div>

                    <span className={`decision ${a.decision}`}>
                      {a.decision}
                    </span>

                    {a.decision === "pending" && (
                      <div className="decision-actions">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            decideApproval(a.id, "approved")
                          }
                        >
                          <CheckCircle2 size={15} />
                          Approve
                        </button>

                        <button
                          type="button"
                          className="danger"
                          disabled={busy}
                          onClick={() =>
                            decideApproval(a.id, "rejected")
                          }
                        >
                          <XCircle size={15} />
                          Reject
                        </button>
                      </div>
                    )}
                  </div>
                ))
              ) : (
                <div className="empty">
                  No approval requests found.
                </div>
              )}
            </div>

            <div className="section-head audit-heading">
              <div>
                <span className="eyebrow">IMMUTABLE ACTIVITY TRAIL</span>
                <h3>Audit events</h3>
              </div>
              <ClipboardList size={20} />
            </div>

            <div className="panel">
              {events.length > 0 ? (
                events.map((ev) => (
                  <div className="audit-row" key={ev.id}>
                    <div>
                      <b>{ev.action}</b>
                      <small>
                        {ev.resource_type} · {ev.resource_id}
                      </small>
                    </div>

                    <span>
                      {new Date(ev.occurred_at).toLocaleString()}
                    </span>
                  </div>
                ))
              ) : (
                <div className="empty">
                  No audit events found.
                </div>
              )}
            </div>
          </section>
        )}

        <footer>
          POOJA REGULASENSE
          <span>Regulatory intelligence. Evidence you can trust.</span>
        </footer>
      </main>
    </div>
  );
}
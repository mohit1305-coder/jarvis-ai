"use client";

import React, { useEffect, useState } from "react";
import { Download, ExternalLink, Globe, Loader2, Search, Sparkles } from "lucide-react";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { apiFetch, getApiBase, getStoredToken } from "@/services/api";

interface Report {
  id: string;
  query: string;
  mode: string;
  search_engine?: string;
  subtasks: string[];
  sources: { index: number; title: string; url: string; snippet: string }[];
  report_markdown: string;
  created_at: string | null;
}

export function ResearchView() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState<"quick" | "deep">("deep");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [active, setActive] = useState<Report | null>(null);
  const [reports, setReports] = useState<Report[]>([]);

  useEffect(() => {
    apiFetch<{ reports: Report[] }>("/api/research/reports")
      .then((res) => setReports(res.reports))
      .catch(() => {});
  }, []);

  async function runResearch(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setError("");
    setLoading(true);
    try {
      const res = await apiFetch<{ report: Report }>("/api/research/deep", {
        method: "POST",
        body: JSON.stringify({ query: query.trim(), mode }),
      });
      setActive(res.report);
      setReports((prev) => [res.report, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Research failed.");
    } finally {
      setLoading(false);
    }
  }

  async function downloadPdf(reportId: string) {
    const token = getStoredToken();
    const res = await fetch(`${getApiBase()}/api/research/reports/${reportId}/pdf`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      credentials: "include",
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `jarvis_research_${reportId.slice(0, 8)}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-6">
      <div className="glass-panel glass-glow rounded-3xl p-6 space-y-4">
        <div className="flex items-center gap-3">
          <Globe className="w-6 h-6 text-cyan-300" />
          <div>
            <h1 className="text-2xl font-extrabold text-gradient">AI Web Search & Deep Research</h1>
            <p className="text-xs text-[var(--text-secondary)]">
              Breaks questions into subtasks, retrieves live web sources with citations, compares viewpoints, and exports to PDF.
            </p>
          </div>
        </div>

        <form onSubmit={runResearch} className="flex flex-col sm:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-cyan-300 absolute left-3 top-3" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="e.g., Compare FastAPI vs Node.js for AI agent backends in 2026"
              className="input-jarvis w-full rounded-xl pl-10 pr-3 py-2.5 text-sm"
            />
          </div>
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as "quick" | "deep")}
            className="input-jarvis rounded-xl px-3 py-2.5 text-sm"
          >
            <option value="deep">Deep Research (Multi-step)</option>
            <option value="quick">Quick Search</option>
          </select>
          <button disabled={loading || !query.trim()} className="btn-primary px-5 py-2.5 rounded-xl text-sm flex items-center justify-center gap-2">
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
            {loading ? "Researching..." : "Run Research"}
          </button>
        </form>

        {error && <div className="text-xs text-rose-200 bg-rose-500/10 border border-rose-500/30 rounded-xl p-3">{error}</div>}
      </div>

      <div className="grid lg:grid-cols-4 gap-4">
        <div className="glass-panel rounded-2xl p-4 space-y-2 h-fit">
          <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300 mb-2">Saved Reports</h3>
          {reports.length === 0 ? (
            <p className="text-xs text-[var(--text-muted)]">No research reports yet.</p>
          ) : (
            reports.map((r) => (
              <button
                key={r.id}
                onClick={() => setActive(r)}
                className={`w-full text-left p-2.5 rounded-xl text-xs border transition ${
                  active?.id === r.id
                    ? "bg-cyan-500/15 border-cyan-400/40 text-cyan-100"
                    : "border-transparent hover:bg-white/5 text-[var(--text-secondary)]"
                }`}
              >
                <div className="font-medium truncate">{r.query}</div>
                <div className="text-[10px] text-[var(--text-muted)] mt-0.5 uppercase">
                  {r.mode} • {r.sources.length} sources
                </div>
              </button>
            ))
          )}
        </div>

        <div className="lg:col-span-3 space-y-4">
          {active ? (
            <div className="glass-panel rounded-2xl p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] pb-3">
                <div>
                  <h2 className="text-lg font-bold">{active.query}</h2>
                  <p className="text-xs text-[var(--text-muted)]">
                    Subtasks: {active.subtasks.join(" • ")}
                  </p>
                </div>
                <button
                  onClick={() => downloadPdf(active.id)}
                  className="px-3.5 py-2 rounded-xl border border-cyan-400/40 text-xs text-cyan-200 hover:bg-cyan-500/15 flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" /> Export PDF
                </button>
              </div>

              <MarkdownRenderer content={active.report_markdown} />

              {active.sources.length > 0 && (
                <div className="space-y-2 border-t border-[var(--border-subtle)] pt-4">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">Verified Sources</h3>
                  <div className="grid sm:grid-cols-2 gap-2.5">
                    {active.sources.map((s) => (
                      <a
                        key={s.index}
                        href={s.url}
                        target="_blank"
                        rel="noreferrer"
                        className="rounded-xl border border-[var(--border-subtle)] bg-black/20 p-3 hover:border-cyan-400/45 transition block"
                      >
                        <div className="text-xs font-semibold text-cyan-200 flex items-center justify-between gap-1">
                          <span className="truncate">[{s.index}] {s.title}</span>
                          <ExternalLink className="w-3 h-3 shrink-0" />
                        </div>
                        <p className="text-[11px] text-[var(--text-muted)] mt-1 line-clamp-2">{s.snippet}</p>
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="glass-panel rounded-2xl p-12 text-center text-sm text-[var(--text-muted)]">
              Enter a research topic above to generate a cited report and downloadable PDF.
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

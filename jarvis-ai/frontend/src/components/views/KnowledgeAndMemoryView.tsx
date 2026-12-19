"use client";

import React, { useEffect, useState } from "react";
import { Brain, Database, FileText, Loader2, Plus, Search, Trash2, Upload } from "lucide-react";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { apiFetch } from "@/services/api";
import type { KnowledgeBaseItem } from "@/lib/types";

interface KnowledgeViewProps {
  knowledgeBases: KnowledgeBaseItem[];
  onRefresh: () => void;
}

interface MemoryItem {
  id: string;
  category: string;
  key: string;
  value: string;
}

export function KnowledgeView({ knowledgeBases, onRefresh }: KnowledgeViewProps) {
  const [tab, setTab] = useState<"rag" | "memory">("rag");
  const [kbName, setKbName] = useState("");
  const [selectedKb, setSelectedKb] = useState("");
  const [query, setQuery] = useState("");
  const [qaResult, setQaResult] = useState<{ answer: string; citations: { index: number; title: string; section: string; snippet: string }[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  // Memory
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memKey, setMemKey] = useState("");
  const [memVal, setMemVal] = useState("");
  const [memCat, setMemCat] = useState("preference");

  useEffect(() => {
    if (!selectedKb && knowledgeBases.length > 0) setSelectedKb(knowledgeBases[0].id);
  }, [knowledgeBases, selectedKb]);

  useEffect(() => {
    loadMemories();
  }, []);

  async function loadMemories() {
    const res = await apiFetch<{ memories: MemoryItem[] }>("/api/memory").catch(() => ({ memories: [] }));
    setMemories(res.memories);
  }

  async function createKb(e: React.FormEvent) {
    e.preventDefault();
    if (!kbName.trim()) return;
    await apiFetch("/api/knowledge-bases", { method: "POST", body: JSON.stringify({ name: kbName.trim() }) });
    setKbName("");
    onRefresh();
  }

  async function uploadDoc(file: File) {
    if (!selectedKb) return;
    setBusy(true);
    setNotice(`Parsing & indexing ${file.name}...`);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await apiFetch<{ document: { filename: string; chunk_count: number; embedding_mode: string } }>(
        `/api/knowledge-bases/${selectedKb}/upload`,
        { method: "POST", body: fd }
      );
      setNotice(`Indexed ${res.document.filename} (${res.document.chunk_count} chunks • ${res.document.embedding_mode}).`);
      onRefresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function askDocuments(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setBusy(true);
    try {
      const res = await apiFetch<typeof qaResult>("/api/knowledge-bases/query", {
        method: "POST",
        body: JSON.stringify({ query: query.trim(), knowledge_base_id: selectedKb || null, answer: true }),
      });
      setQaResult(res);
    } finally {
      setBusy(false);
    }
  }

  async function addMemory(e: React.FormEvent) {
    e.preventDefault();
    if (!memKey.trim() || !memVal.trim()) return;
    try {
      await apiFetch("/api/memory", {
        method: "POST",
        body: JSON.stringify({ key: memKey, value: memVal, category: memCat, consent_confirmed: true }),
      });
      setMemKey("");
      setMemVal("");
      loadMemories();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not save memory.");
    }
  }

  async function deleteMem(id: string) {
    await apiFetch(`/api/memory/${id}`, { method: "DELETE" });
    loadMemories();
  }

  const activeKb = knowledgeBases.find((k) => k.id === selectedKb);

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-gradient">Knowledge Base (RAG) & AI Memory</h1>
          <p className="text-xs text-[var(--text-secondary)]">Upload PDF, DOCX, TXT, CSV, XLSX, PPTX, JSON or Images and query them with citations.</p>
        </div>
        <div className="flex rounded-xl bg-black/30 p-1 border border-[var(--border-subtle)] text-xs">
          <button onClick={() => setTab("rag")} className={`px-3.5 py-1.5 rounded-lg ${tab === "rag" ? "bg-cyan-500/20 text-cyan-200 border border-cyan-400/30" : ""}`}>Documents & RAG</button>
          <button onClick={() => setTab("memory")} className={`px-3.5 py-1.5 rounded-lg ${tab === "memory" ? "bg-cyan-500/20 text-cyan-200 border border-cyan-400/30" : ""}`}>Long-Term Memory</button>
        </div>
      </div>

      {notice && <div className="text-xs px-3 py-2 rounded-xl bg-cyan-500/10 border border-cyan-400/30 text-cyan-200">{notice}</div>}

      {tab === "rag" ? (
        <div className="grid lg:grid-cols-3 gap-4">
          <div className="glass-panel rounded-2xl p-4 space-y-3 h-fit">
            <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300 flex items-center gap-1.5"><Database className="w-4 h-4" /> Knowledge Bases</h3>
            <form onSubmit={createKb} className="flex gap-2">
              <input value={kbName} onChange={(e) => setKbName(e.target.value)} placeholder="New KB name..." className="input-jarvis flex-1 rounded-xl px-2.5 py-1.5 text-xs" />
              <button className="btn-primary px-2.5 rounded-xl"><Plus className="w-4 h-4" /></button>
            </form>
            <div className="space-y-1.5">
              {knowledgeBases.map((kb) => (
                <button
                  key={kb.id}
                  onClick={() => setSelectedKb(kb.id)}
                  className={`w-full p-2.5 rounded-xl text-left text-xs border transition ${selectedKb === kb.id ? "bg-cyan-500/15 border-cyan-400/40" : "border-transparent hover:bg-white/5"}`}
                >
                  <div className="font-semibold">{kb.name}</div>
                  <div className="text-[10px] text-[var(--text-muted)]">{kb.document_count} documents</div>
                </button>
              ))}
            </div>
          </div>

          <div className="lg:col-span-2 space-y-4">
            <div className="glass-panel rounded-2xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold text-sm">{activeKb?.name || "Select a Knowledge Base"}</h3>
                <label className="btn-primary px-3.5 py-2 rounded-xl text-xs cursor-pointer flex items-center gap-1.5">
                  <Upload className="w-3.5 h-3.5" /> Upload Document
                  <input type="file" accept=".pdf,.docx,.txt,.md,.csv,.xlsx,.pptx,.json,image/*" className="hidden" onChange={(e) => e.target.files?.[0] && uploadDoc(e.target.files[0])} />
                </label>
              </div>
              <div className="space-y-1.5">
                {activeKb?.documents.length ? activeKb.documents.map((d) => (
                  <div key={d.id} className="flex items-center justify-between rounded-xl bg-black/25 px-3 py-2 text-xs border border-[var(--border-subtle)]">
                    <div className="flex items-center gap-2 min-w-0">
                      <FileText className="w-4 h-4 text-cyan-300 shrink-0" />
                      <span className="truncate font-medium">{d.filename}</span>
                      <span className="text-[10px] text-[var(--text-muted)]">{d.chunk_count} chunks • {d.embedding_mode}</span>
                    </div>
                    <button onClick={async () => { await apiFetch(`/api/documents/${d.id}`, { method: "DELETE" }); onRefresh(); }} className="text-[var(--text-muted)] hover:text-rose-400">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                )) : (
                  <p className="text-xs text-[var(--text-muted)] py-3">Upload a PDF, Word, Excel, CSV, PowerPoint, or text file to index it.</p>
                )}
              </div>
            </div>

            <div className="glass-panel rounded-2xl p-4 space-y-3">
              <form onSubmit={askDocuments} className="flex gap-2">
                <div className="relative flex-1">
                  <Search className="w-4 h-4 text-cyan-300 absolute left-3 top-2.5" />
                  <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Ask a question about your uploaded documents..." className="input-jarvis w-full rounded-xl pl-9 pr-3 py-2 text-xs" />
                </div>
                <button disabled={busy || !query.trim()} className="btn-primary px-4 py-2 rounded-xl text-xs flex items-center gap-1.5">
                  {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null} Ask RAG
                </button>
              </form>
              {qaResult && (
                <div className="space-y-2 border-t border-[var(--border-subtle)] pt-3">
                  <MarkdownRenderer content={qaResult.answer} />
                  <div className="flex flex-wrap gap-1.5">
                    {qaResult.citations.map((c) => (
                      <span key={c.index} className="text-[10px] px-2 py-1 rounded-full bg-blue-500/15 border border-blue-400/30 text-blue-200">
                        [{c.index}] {c.title} • {c.section}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <form onSubmit={addMemory} className="glass-panel rounded-2xl p-4 grid sm:grid-cols-4 gap-2.5">
            <select value={memCat} onChange={(e) => setMemCat(e.target.value)} className="input-jarvis rounded-xl px-3 py-2 text-xs">
              <option value="preference">Preference</option>
              <option value="instruction">Instruction</option>
              <option value="project">Active Project</option>
              <option value="command">Frequent Command</option>
              <option value="fact">User Fact</option>
            </select>
            <input value={memKey} onChange={(e) => setMemKey(e.target.value)} placeholder="Key (e.g., Coding Stack)" className="input-jarvis rounded-xl px-3 py-2 text-xs" />
            <input value={memVal} onChange={(e) => setMemVal(e.target.value)} placeholder="Value (e.g., Next.js + Tailwind + FastAPI)" className="input-jarvis rounded-xl px-3 py-2 text-xs" />
            <button className="btn-primary rounded-xl py-2 text-xs flex items-center justify-center gap-1.5"><Brain className="w-3.5 h-3.5" /> Save Memory</button>
          </form>
          <div className="grid md:grid-cols-2 gap-3">
            {memories.length === 0 ? (
              <div className="glass-panel rounded-2xl p-8 text-center text-xs text-[var(--text-muted)] md:col-span-2">No memories saved yet.</div>
            ) : (
              memories.map((m) => (
                <div key={m.id} className="glass-panel rounded-2xl p-4 flex items-start justify-between gap-3">
                  <div className="space-y-1">
                    <span className="text-[10px] uppercase tracking-wider text-cyan-300 font-semibold">{m.category}</span>
                    <div className="text-sm font-semibold">{m.key}</div>
                    <p className="text-xs text-[var(--text-secondary)]">{m.value}</p>
                  </div>
                  <button onClick={() => deleteMem(m.id)} className="text-[var(--text-muted)] hover:text-rose-400"><Trash2 className="w-4 h-4" /></button>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}

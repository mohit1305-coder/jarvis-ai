"use client";

import React, { useEffect, useState } from "react";
import {
  Check,
  Code2,
  ExternalLink,
  FileCode,
  Folder,
  FolderPlus,
  Loader2,
  Play,
  Save,
  Sparkles,
  Square,
  Terminal,
} from "lucide-react";
import { apiFetch } from "@/services/api";
import type { ProjectItem } from "@/lib/types";

interface CodingViewProps {
  projects: ProjectItem[];
  onRefreshProjects: () => void;
}

interface TreeEntry {
  path: string;
  type: "file" | "dir";
  size: number;
}

export function CodingView({ projects, onRefreshProjects }: CodingViewProps) {
  const [selectedId, setSelectedId] = useState<string>("");
  const [activeProj, setActiveProj] = useState<ProjectItem | null>(null);
  const [tree, setTree] = useState<TreeEntry[]>([]);
  const [activeFile, setActiveFile] = useState("");
  const [fileContent, setFileContent] = useState("");
  const [saving, setSaving] = useState(false);

  // Create modal state
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState("");
  const [newTemplate, setNewTemplate] = useState("react-tailwind");
  const [newDesc, setNewDesc] = useState("");

  // AI edit state
  const [instruction, setInstruction] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [proposal, setProposal] = useState<{ summary: string; files: { path: string; content: string }[] } | null>(null);

  // Terminal / server
  const [cmdInput, setCmdInput] = useState("git status");
  const [termOut, setTermOut] = useState("");
  const [serverProcId, setServerProcId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!selectedId && projects.length > 0) setSelectedId(projects[0].id);
  }, [projects, selectedId]);

  useEffect(() => {
    if (!selectedId) return;
    loadProject(selectedId);
  }, [selectedId]);

  async function loadProject(id: string) {
    try {
      const res = await apiFetch<{ project: ProjectItem; files: TreeEntry[] }>(`/api/projects/${id}`);
      setActiveProj(res.project);
      setTree(res.files);
      setPreviewUrl(res.project.dev_server_url || "");
      const firstFile = res.files.find((f) => f.type === "file");
      if (firstFile) openFile(id, firstFile.path);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not load project.");
    }
  }

  async function openFile(projId: string, relPath: string) {
    const res = await apiFetch<{ path: string; content: string }>(
      `/api/projects/${projId}/file?path=${encodeURIComponent(relPath)}`
    );
    setActiveFile(res.path);
    setFileContent(res.content);
  }

  async function saveFile() {
    if (!activeProj || !activeFile) return;
    setSaving(true);
    try {
      await apiFetch(`/api/projects/${activeProj.id}/file`, {
        method: "PUT",
        body: JSON.stringify({ path: activeFile, content: fileContent }),
      });
      setNotice(`Saved ${activeFile}`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  }

  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    try {
      const res = await apiFetch<{ project: ProjectItem }>("/api/projects", {
        method: "POST",
        body: JSON.stringify({ name: newName, template: newTemplate, description: newDesc }),
      });
      setShowCreate(false);
      setNewName("");
      setNewDesc("");
      onRefreshProjects();
      setSelectedId(res.project.id);
      setNotice(`Scaffolded '${res.project.name}' at ${res.project.path}`);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Project creation failed.");
    }
  }

  async function openVSCode() {
    if (!activeProj) return;
    const res = await apiFetch<{ ok: boolean; message: string }>(`/api/projects/${activeProj.id}/vscode`, { method: "POST" });
    setNotice(res.message);
  }

  async function runAIPropose() {
    if (!activeProj || !instruction.trim()) return;
    setAiLoading(true);
    setProposal(null);
    try {
      const res = await apiFetch<{ ok: boolean; summary?: string; proposed_files?: { path: string; content: string }[]; error?: string }>(
        `/api/projects/${activeProj.id}/ai-edit`,
        { method: "POST", body: JSON.stringify({ instruction }) }
      );
      if (res.ok && res.proposed_files?.length) {
        setProposal({ summary: res.summary || "Proposed changes", files: res.proposed_files });
      } else {
        setNotice(res.error || "No file edits proposed.");
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "AI coding error.");
    } finally {
      setAiLoading(false);
    }
  }

  async function applyProposal() {
    if (!activeProj || !proposal) return;
    const res = await apiFetch<{ changed_files: string[] }>(`/api/projects/${activeProj.id}/apply-files`, {
      method: "POST",
      body: JSON.stringify({ files: proposal.files, summary: proposal.summary }),
    });
    setProposal(null);
    setNotice(`Applied ${res.changed_files.length} files: ${res.changed_files.join(", ")}`);
    loadProject(activeProj.id);
  }

  async function runCmd() {
    if (!activeProj || !cmdInput.trim()) return;
    const argv = cmdInput.trim().split(/\s+/);
    setTermOut(`$ ${cmdInput}\nRunning...`);
    try {
      const res = await apiFetch<{ ok: boolean; stdout?: string; stderr?: string; message?: string }>(
        `/api/projects/${activeProj.id}/run`,
        { method: "POST", body: JSON.stringify({ argv }) }
      );
      setTermOut(`$ ${cmdInput}\n${res.stdout || ""}${res.stderr || ""}${res.message ? `\n[${res.message}]` : ""}`);
    } catch (err) {
      setTermOut(err instanceof Error ? err.message : "Command failed.");
    }
  }

  async function startPreview() {
    if (!activeProj) return;
    const res = await apiFetch<{ ok: boolean; url?: string; process_id?: string; message?: string }>(
      `/api/projects/${activeProj.id}/dev-server/start`,
      { method: "POST", body: JSON.stringify({ port: 5173 }) }
    );
    if (res.ok && res.url) {
      setPreviewUrl(res.url);
      setServerProcId(res.process_id || null);
      setNotice(`Dev server started at ${res.url}`);
    } else {
      setNotice(res.message || "Could not start server.");
    }
  }

  async function stopPreview() {
    if (!serverProcId) return;
    await apiFetch(`/api/projects/processes/${serverProcId}/stop`, { method: "POST" });
    setServerProcId(null);
    setNotice("Stopped dev server.");
  }

  return (
    <div className="flex-1 flex flex-col min-h-0 p-4 gap-3 overflow-y-auto">
      {/* Toolbar */}
      <div className="glass-panel rounded-2xl p-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <Code2 className="w-5 h-5 text-cyan-300" />
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="input-jarvis rounded-xl px-3 py-1.5 text-xs min-w-[200px]"
          >
            <option value="">Select Project...</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>{p.name} ({p.tech_stack})</option>
            ))}
          </select>
          <button
            onClick={() => setShowCreate((v) => !v)}
            className="btn-primary px-3 py-1.5 rounded-xl text-xs flex items-center gap-1.5"
          >
            <FolderPlus className="w-3.5 h-3.5" /> New Project
          </button>
          {activeProj && (
            <>
              <button onClick={openVSCode} className="px-3 py-1.5 rounded-xl border border-cyan-400/35 text-xs hover:bg-cyan-500/10 flex items-center gap-1.5">
                <ExternalLink className="w-3.5 h-3.5" /> Open in VS Code
              </button>
              {serverProcId ? (
                <button onClick={stopPreview} className="px-3 py-1.5 rounded-xl border border-rose-400/40 bg-rose-500/15 text-xs text-rose-200 flex items-center gap-1.5">
                  <Square className="w-3.5 h-3.5" /> Stop Server
                </button>
              ) : (
                <button onClick={startPreview} className="px-3 py-1.5 rounded-xl border border-emerald-400/40 bg-emerald-500/15 text-xs text-emerald-200 flex items-center gap-1.5">
                  <Play className="w-3.5 h-3.5" /> Start Dev Server
                </button>
              )}
            </>
          )}
        </div>
        {notice && <span className="text-[11px] text-cyan-200">{notice}</span>}
      </div>

      {showCreate && (
        <form onSubmit={createProject} className="glass-panel rounded-2xl p-4 grid sm:grid-cols-4 gap-3 items-end">
          <div>
            <label className="text-[11px] text-[var(--text-secondary)] block mb-1">Project Name</label>
            <input required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="my-portfolio" className="input-jarvis w-full rounded-xl px-3 py-2 text-xs" />
          </div>
          <div>
            <label className="text-[11px] text-[var(--text-secondary)] block mb-1">Template Stack</label>
            <select value={newTemplate} onChange={(e) => setNewTemplate(e.target.value)} className="input-jarvis w-full rounded-xl px-3 py-2 text-xs">
              <option value="react-tailwind">React + Vite + Tailwind</option>
              <option value="html-css-js">HTML / CSS / JS</option>
              <option value="python-fastapi">Python FastAPI</option>
              <option value="python-ml">Python ML Project</option>
            </select>
          </div>
          <div>
            <label className="text-[11px] text-[var(--text-secondary)] block mb-1">Description</label>
            <input value={newDesc} onChange={(e) => setNewDesc(e.target.value)} placeholder="Modern portfolio website" className="input-jarvis w-full rounded-xl px-3 py-2 text-xs" />
          </div>
          <button type="submit" className="btn-primary py-2 rounded-xl text-xs">Scaffold Project</button>
        </form>
      )}

      {!activeProj ? (
        <div className="glass-panel rounded-2xl p-12 text-center text-sm text-[var(--text-muted)]">
          Create a new project or say &quot;Hey Jarvis, create a React portfolio website&quot; in JARVIS Mode.
        </div>
      ) : (
        <div className="grid lg:grid-cols-12 gap-3 flex-1 min-h-[520px]">
          {/* File Explorer */}
          <div className="lg:col-span-3 glass-panel rounded-2xl p-3 overflow-y-auto space-y-1">
            <div className="text-[11px] uppercase tracking-wider font-bold text-cyan-300 px-2 pb-2">Files</div>
            {tree.map((entry) => (
              <button
                key={entry.path}
                onClick={() => entry.type === "file" && openFile(activeProj.id, entry.path)}
                className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-xs text-left truncate transition ${
                  activeFile === entry.path ? "bg-cyan-500/20 text-cyan-200" : "hover:bg-white/5 text-[var(--text-secondary)]"
                }`}
              >
                {entry.type === "dir" ? <Folder className="w-3.5 h-3.5 text-amber-300 shrink-0" /> : <FileCode className="w-3.5 h-3.5 text-cyan-300 shrink-0" />}
                <span className="truncate">{entry.path}</span>
              </button>
            ))}
          </div>

          {/* Code Editor + Terminal */}
          <div className="lg:col-span-6 flex flex-col gap-3">
            <div className="glass-panel rounded-2xl p-3 flex flex-col flex-1 min-h-[300px]">
              <div className="flex items-center justify-between mb-2">
                <span className="text-xs font-mono text-cyan-300">{activeFile || "Select a file"}</span>
                <button onClick={saveFile} disabled={saving || !activeFile} className="px-3 py-1 rounded-lg btn-primary text-xs flex items-center gap-1">
                  <Save className="w-3 h-3" /> {saving ? "Saving..." : "Save"}
                </button>
              </div>
              <textarea
                value={fileContent}
                onChange={(e) => setFileContent(e.target.value)}
                spellCheck={false}
                className="flex-1 w-full bg-[#020817] border border-[var(--border-subtle)] rounded-xl p-3 font-mono text-xs text-slate-100 outline-none resize-none leading-relaxed"
              />
            </div>

            <div className="glass-panel rounded-2xl p-3 space-y-2">
              <div className="flex items-center gap-2">
                <Terminal className="w-4 h-4 text-cyan-300" />
                <input
                  value={cmdInput}
                  onChange={(e) => setCmdInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && runCmd()}
                  placeholder="Allowlisted command: npm install, npm run build, git status, pytest"
                  className="input-jarvis flex-1 rounded-lg px-2.5 py-1.5 font-mono text-xs"
                />
                <button onClick={runCmd} className="px-3 py-1.5 rounded-lg border border-cyan-400/40 text-xs hover:bg-cyan-500/15">Run</button>
              </div>
              {termOut && (
                <pre className="bg-[#020817] border border-[var(--border-subtle)] rounded-xl p-2.5 font-mono text-[11px] max-h-36 overflow-auto text-emerald-200 whitespace-pre-wrap">
                  {termOut}
                </pre>
              )}
            </div>
          </div>

          {/* AI Multi-File Edit & Preview */}
          <div className="lg:col-span-3 flex flex-col gap-3">
            <div className="glass-panel rounded-2xl p-3 space-y-2.5">
              <div className="text-[11px] uppercase tracking-wider font-bold text-cyan-300 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5" /> AI Software Engineer
              </div>
              <textarea
                rows={4}
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
                placeholder="Describe changes (e.g., 'Add a dark pricing section and contact form to App.jsx')"
                className="input-jarvis w-full rounded-xl p-2.5 text-xs"
              />
              <button
                onClick={runAIPropose}
                disabled={aiLoading || !instruction.trim()}
                className="btn-primary w-full py-2 rounded-xl text-xs flex items-center justify-center gap-1.5"
              >
                {aiLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                Propose Multi-File Edit
              </button>

              {proposal && (
                <div className="rounded-xl border border-emerald-400/35 bg-emerald-500/10 p-2.5 space-y-2 text-xs">
                  <div className="font-semibold text-emerald-200">{proposal.summary}</div>
                  <ul className="text-[11px] text-slate-300 space-y-0.5">
                    {proposal.files.map((f) => <li key={f.path}>• {f.path}</li>)}
                  </ul>
                  <button onClick={applyProposal} className="w-full py-1.5 rounded-lg bg-emerald-500/30 border border-emerald-400/50 text-emerald-100 flex items-center justify-center gap-1 font-semibold">
                    <Check className="w-3.5 h-3.5" /> Approve & Apply
                  </button>
                </div>
              )}
            </div>

            {previewUrl && (
              <div className="glass-panel rounded-2xl p-3 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-cyan-300">Live Preview</span>
                  <a href={previewUrl} target="_blank" rel="noreferrer" className="text-[11px] text-cyan-200 underline flex items-center gap-1">
                    Open <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
                <iframe src={previewUrl} title="Project Preview" className="w-full h-44 rounded-xl bg-white border border-[var(--border-subtle)]" />
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

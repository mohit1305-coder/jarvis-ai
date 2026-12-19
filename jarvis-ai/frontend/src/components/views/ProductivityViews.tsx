"use client";

import React, { useEffect, useState } from "react";
import { Calendar as CalIcon, CheckCircle2, Circle, Code2, ExternalLink, FileText, Mail, Plus, Trash2 } from "lucide-react";
import { apiFetch } from "@/services/api";
import type { NavView, ProjectItem, TaskItem } from "@/lib/types";

export function TasksView({ tasks, onRefresh }: { tasks: TaskItem[]; onRefresh: () => void }) {
  const [title, setTitle] = useState("");
  const [dueTime, setDueTime] = useState("10:00");
  const [focusMin, setFocusMin] = useState(30);
  const [emailTo, setEmailTo] = useState("");
  const [emailSubj, setEmailSubj] = useState("");
  const [emailBody, setEmailBody] = useState("");
  const [emailNotice, setEmailNotice] = useState("");

  async function addTask(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    await apiFetch("/api/tasks", { method: "POST", body: JSON.stringify({ title, due_time: dueTime, focus_minutes: focusMin }) });
    setTitle("");
    onRefresh();
  }

  async function toggle(t: TaskItem) {
    await apiFetch(`/api/tasks/${t.id}`, { method: "PATCH", body: JSON.stringify({ completed: !t.completed }) });
    onRefresh();
  }

  async function queueEmail(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch<{ message: string }>("/api/email/draft-approval", {
      method: "POST",
      body: JSON.stringify({ to: emailTo, subject: emailSubj, body: emailBody }),
    });
    setEmailNotice(res.message);
    setEmailTo(""); setEmailSubj(""); setEmailBody("");
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-6">
      <h1 className="text-2xl font-extrabold text-gradient">Tasks & Email Draft Approvals</h1>
      <form onSubmit={addTask} className="glass-panel rounded-2xl p-4 grid sm:grid-cols-4 gap-2.5">
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="New task title..." className="input-jarvis sm:col-span-2 rounded-xl px-3 py-2 text-sm" />
        <input value={dueTime} onChange={(e) => setDueTime(e.target.value)} placeholder="Time (e.g., 14:30)" className="input-jarvis rounded-xl px-3 py-2 text-xs" />
        <div className="flex gap-2">
          <input type="number" min={5} max={240} value={focusMin} onChange={(e) => setFocusMin(Number(e.target.value))} className="input-jarvis w-20 rounded-xl px-2 py-2 text-xs" title="Focus minutes" />
          <button className="btn-primary flex-1 rounded-xl text-xs flex items-center justify-center gap-1"><Plus className="w-4 h-4" /> Add</button>
        </div>
      </form>

      <div className="space-y-2">
        {tasks.map((t) => (
          <div key={t.id} className="glass-panel rounded-2xl p-3.5 flex items-center justify-between gap-3">
            <button onClick={() => toggle(t)} className="flex items-center gap-3 text-left flex-1">
              {t.completed ? <CheckCircle2 className="w-5 h-5 text-emerald-400" /> : <Circle className="w-5 h-5 text-cyan-400" />}
              <div>
                <div className={`text-sm font-medium ${t.completed ? "line-through text-[var(--text-muted)]" : ""}`}>{t.title}</div>
                <div className="text-[11px] text-[var(--text-muted)]">{t.due_date} {t.due_time && `• ${t.due_time}`} • {t.focus_minutes} min focus</div>
              </div>
            </button>
            <button onClick={async () => { await apiFetch(`/api/tasks/${t.id}`, { method: "DELETE" }); onRefresh(); }} className="text-[var(--text-muted)] hover:text-rose-400"><Trash2 className="w-4 h-4" /></button>
          </div>
        ))}
      </div>

      <form onSubmit={queueEmail} className="glass-panel rounded-2xl p-5 space-y-3">
        <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-cyan-300">
          <Mail className="w-4 h-4" /> Draft Email (Requires Explicit Approval Before Sending)
        </div>
        <div className="grid sm:grid-cols-2 gap-2.5">
          <input required type="email" value={emailTo} onChange={(e) => setEmailTo(e.target.value)} placeholder="Recipient email" className="input-jarvis rounded-xl px-3 py-2 text-xs" />
          <input required value={emailSubj} onChange={(e) => setEmailSubj(e.target.value)} placeholder="Subject" className="input-jarvis rounded-xl px-3 py-2 text-xs" />
        </div>
        <textarea required rows={3} value={emailBody} onChange={(e) => setEmailBody(e.target.value)} placeholder="Email body..." className="input-jarvis w-full rounded-xl p-3 text-xs" />
        <div className="flex items-center justify-between gap-2">
          <button className="btn-primary px-4 py-2 rounded-xl text-xs">Queue for Approval</button>
          {emailNotice && <span className="text-xs text-emerald-300">{emailNotice}</span>}
        </div>
      </form>
    </div>
  );
}

export function CalendarView() {
  const [events, setEvents] = useState<{ id: string; title: string; start_iso: string; description: string }[]>([]);
  const [title, setTitle] = useState("");
  const [startIso, setStartIso] = useState(new Date().toISOString().slice(0, 16));

  const load = () => apiFetch<{ events: typeof events }>("/api/calendar").then((r) => setEvents(r.events)).catch(() => {});
  useEffect(() => { load(); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    await apiFetch("/api/calendar", { method: "POST", body: JSON.stringify({ title, start_iso: startIso }) });
    setTitle("");
    load();
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-5">
      <h1 className="text-2xl font-extrabold text-gradient flex items-center gap-2"><CalIcon className="w-6 h-6 text-cyan-300" /> Calendar & Reminders</h1>
      <form onSubmit={add} className="glass-panel rounded-2xl p-4 flex flex-col sm:flex-row gap-2.5">
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Meeting or reminder title..." className="input-jarvis flex-1 rounded-xl px-3 py-2 text-sm" />
        <input type="datetime-local" value={startIso} onChange={(e) => setStartIso(e.target.value)} className="input-jarvis rounded-xl px-3 py-2 text-xs" />
        <button className="btn-primary px-5 py-2 rounded-xl text-xs">Add Event</button>
      </form>
      <div className="grid md:grid-cols-2 gap-3">
        {events.length === 0 ? <div className="glass-panel rounded-2xl p-8 text-xs text-[var(--text-muted)] md:col-span-2">No upcoming events.</div> : events.map((ev) => (
          <div key={ev.id} className="glass-panel rounded-2xl p-4 flex items-center justify-between">
            <div>
              <div className="font-semibold text-sm">{ev.title}</div>
              <div className="text-xs text-cyan-300 mt-0.5">{ev.start_iso.replace("T", " ")}</div>
            </div>
            <button onClick={async () => { await apiFetch(`/api/calendar/${ev.id}`, { method: "DELETE" }); load(); }} className="text-[var(--text-muted)] hover:text-rose-400"><Trash2 className="w-4 h-4" /></button>
          </div>
        ))}
      </div>
    </div>
  );
}

export function NotesView() {
  const [notes, setNotes] = useState<{ id: string; title: string; content: string; updated_at: string }[]>([]);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");

  const load = () => apiFetch<{ notes: typeof notes }>("/api/notes").then((r) => setNotes(r.notes)).catch(() => {});
  useEffect(() => { load(); }, []);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    if (!title.trim()) return;
    await apiFetch("/api/notes", { method: "POST", body: JSON.stringify({ title, content }) });
    setTitle(""); setContent("");
    load();
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-5">
      <h1 className="text-2xl font-extrabold text-gradient flex items-center gap-2"><FileText className="w-6 h-6 text-cyan-300" /> Notes</h1>
      <form onSubmit={add} className="glass-panel rounded-2xl p-4 space-y-2.5">
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Note title..." className="input-jarvis w-full rounded-xl px-3 py-2 text-sm" />
        <textarea rows={3} value={content} onChange={(e) => setContent(e.target.value)} placeholder="Write ideas, meeting summaries, or snippets..." className="input-jarvis w-full rounded-xl p-3 text-xs" />
        <button className="btn-primary px-5 py-2 rounded-xl text-xs">Save Note</button>
      </form>
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
        {notes.map((n) => (
          <div key={n.id} className="glass-panel rounded-2xl p-4 space-y-2">
            <div className="flex justify-between items-start gap-2">
              <div className="font-semibold text-sm">{n.title}</div>
              <button onClick={async () => { await apiFetch(`/api/notes/${n.id}`, { method: "DELETE" }); load(); }} className="text-[var(--text-muted)] hover:text-rose-400"><Trash2 className="w-3.5 h-3.5" /></button>
            </div>
            <p className="text-xs text-[var(--text-secondary)] whitespace-pre-wrap">{n.content}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

export function ProjectsView({ projects, onNavigate }: { projects: ProjectItem[]; onNavigate: (v: NavView) => void }) {
  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold text-gradient">My Projects</h1>
        <button onClick={() => onNavigate("coding")} className="btn-primary px-4 py-2 rounded-xl text-xs flex items-center gap-1.5">
          <Code2 className="w-4 h-4" /> Open Coding Workspace
        </button>
      </div>
      {projects.length === 0 ? (
        <div className="glass-panel rounded-2xl p-10 text-center text-sm text-[var(--text-muted)]">
          No projects scaffolded yet. Use AI Coding Assistant or voice command &quot;Hey Jarvis, create a React portfolio website&quot;.
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {projects.map((p) => (
            <div key={p.id} className="glass-panel rounded-2xl p-5 space-y-2">
              <div className="flex items-center justify-between">
                <div className="font-bold">{p.name}</div>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-cyan-500/15 border border-cyan-400/30 text-cyan-200">{p.tech_stack}</span>
              </div>
              <p className="text-xs text-[var(--text-secondary)]">{p.description || "JARVIS-managed software project."}</p>
              <div className="text-[10px] font-mono text-[var(--text-muted)] truncate">{p.path}</div>
              <div className="flex gap-2 pt-2">
                <button
                  onClick={() => apiFetch(`/api/projects/${p.id}/vscode`, { method: "POST" })}
                  className="px-3 py-1.5 rounded-lg border border-cyan-400/35 text-xs hover:bg-cyan-500/10 flex items-center gap-1"
                >
                  <ExternalLink className="w-3 h-3" /> Open in VS Code
                </button>
                <button onClick={() => onNavigate("coding")} className="px-3 py-1.5 rounded-lg bg-white/10 text-xs hover:bg-white/15">Inspect Files</button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

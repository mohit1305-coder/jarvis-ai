"use client";

import React, { useEffect, useState } from "react";
import { Bot, Loader2, Play, ShieldAlert, Terminal, Upload } from "lucide-react";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { apiFetch } from "@/services/api";

interface AgentDef {
  id: string;
  name: string;
  description: string;
  requires_approval: boolean;
}

interface AgentRun {
  id: string;
  agent_type: string;
  objective: string;
  status: string;
  steps: { agent: string; status: string; detail: string }[];
  result: string;
  created_at: string | null;
}

export function AgentsView() {
  const [tab, setTab] = useState<"agents" | "interpreter">("agents");
  const [agents, setAgents] = useState<AgentDef[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [selectedAgent, setSelectedAgent] = useState("auto");
  const [objective, setObjective] = useState("");
  const [busy, setBusy] = useState(false);

  // Interpreter state
  const [code, setCode] = useState(
    "# Sandboxed Python Code Interpreter\nimport math\nnums = [2, 4, 6, 8, 10]\nprint('Mean:', sum(nums) / len(nums))\nprint('Sqrt(144):', math.sqrt(144))"
  );
  const [dataset, setDataset] = useState<File | null>(null);
  const [pyBusy, setPyBusy] = useState(false);
  const [pyRes, setPyRes] = useState<{
    ok: boolean;
    stdout: string;
    stderr: string;
    execution_mode: string;
    duration_ms: number;
    charts: { name: string; data_base64: string }[];
  } | null>(null);

  useEffect(() => {
    apiFetch<{ agents: AgentDef[]; runs: AgentRun[] }>("/api/agents")
      .then((res) => {
        setAgents(res.agents);
        setRuns(res.runs);
      })
      .catch(() => {});
  }, []);

  async function runAgent(e: React.FormEvent) {
    e.preventDefault();
    if (!objective.trim()) return;
    setBusy(true);
    try {
      const res = await apiFetch<{ run: AgentRun }>("/api/agents/run", {
        method: "POST",
        body: JSON.stringify({ objective: objective.trim(), agent: selectedAgent }),
      });
      setRuns((prev) => [res.run, ...prev]);
      setObjective("");
    } finally {
      setBusy(false);
    }
  }

  async function runPython() {
    setPyBusy(true);
    try {
      const fd = new FormData();
      fd.append("code", code);
      fd.append("timeout_seconds", "15");
      if (dataset) fd.append("dataset", dataset);
      const res = await apiFetch<typeof pyRes>("/api/interpreter/run", { method: "POST", body: fd });
      setPyRes(res);
    } finally {
      setPyBusy(false);
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-gradient">AI Agents & Code Interpreter</h1>
          <p className="text-xs text-[var(--text-secondary)]">
            10 specialized orchestrated agents with safety approval gates + isolated AST-guarded Python sandbox.
          </p>
        </div>
        <div className="flex rounded-xl bg-black/30 p-1 border border-[var(--border-subtle)] text-xs">
          <button
            onClick={() => setTab("agents")}
            className={`px-3.5 py-1.5 rounded-lg transition ${tab === "agents" ? "bg-cyan-500/20 text-cyan-200 border border-cyan-400/30" : ""}`}
          >
            Agent Orchestrator
          </button>
          <button
            onClick={() => setTab("interpreter")}
            className={`px-3.5 py-1.5 rounded-lg transition ${tab === "interpreter" ? "bg-cyan-500/20 text-cyan-200 border border-cyan-400/30" : ""}`}
          >
            Python Interpreter
          </button>
        </div>
      </div>

      {tab === "agents" ? (
        <>
          <form onSubmit={runAgent} className="glass-panel glass-glow rounded-2xl p-4 space-y-3">
            <div className="flex flex-col sm:flex-row gap-2.5">
              <select
                value={selectedAgent}
                onChange={(e) => setSelectedAgent(e.target.value)}
                className="input-jarvis rounded-xl px-3 py-2.5 text-xs"
              >
                <option value="auto">Auto-Route (Orchestrator)</option>
                {agents.map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
              <input
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                placeholder="Assign a multi-step goal (sensitive actions pause for approval)..."
                className="input-jarvis flex-1 rounded-xl px-3 py-2.5 text-sm"
              />
              <button disabled={busy || !objective.trim()} className="btn-primary px-5 py-2.5 rounded-xl text-xs flex items-center gap-1.5">
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />} Run
              </button>
            </div>
          </form>

          <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
            {agents.map((a) => (
              <button
                key={a.id}
                onClick={() => setSelectedAgent(a.id)}
                className={`glass-panel rounded-xl p-3 text-left text-xs space-y-1 transition ${
                  selectedAgent === a.id ? "border-cyan-400/60 bg-cyan-500/10" : "hover:border-cyan-400/30"
                }`}
              >
                <div className="flex items-center justify-between">
                  <Bot className="w-4 h-4 text-cyan-300" />
                  {a.requires_approval && <ShieldAlert className="w-3.5 h-3.5 text-amber-400" aria-label="Approval required for sensitive actions" />}
                </div>
                <div className="font-semibold">{a.name}</div>
                <div className="text-[10px] text-[var(--text-muted)] line-clamp-2">{a.description}</div>
              </button>
            ))}
          </div>

          <div className="space-y-3">
            <h2 className="text-xs font-bold uppercase tracking-wider text-cyan-300">Execution History</h2>
            {runs.length === 0 ? (
              <div className="glass-panel rounded-2xl p-8 text-center text-xs text-[var(--text-muted)]">No agent runs yet.</div>
            ) : (
              runs.map((r) => (
                <div key={r.id} className="glass-panel rounded-2xl p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-semibold text-sm">{r.objective}</div>
                    <span className={`text-[10px] px-2 py-0.5 rounded-full uppercase font-semibold border ${
                      r.status === "completed" ? "border-emerald-400/40 bg-emerald-500/15 text-emerald-200" :
                      r.status === "awaiting_approval" ? "border-amber-400/40 bg-amber-500/15 text-amber-200" :
                      "border-rose-400/40 bg-rose-500/15 text-rose-200"
                    }`}>
                      {r.status} • {r.agent_type}
                    </span>
                  </div>
                  <div className="space-y-1 text-[11px] text-[var(--text-secondary)]">
                    {r.steps.map((s, idx) => (
                      <div key={idx}>• <span className="text-cyan-300 font-medium">{s.agent}</span>: {s.detail}</div>
                    ))}
                  </div>
                  {r.result && <div className="border-t border-[var(--border-subtle)] pt-2"><MarkdownRenderer content={r.result} /></div>}
                </div>
              ))
            )}
          </div>
        </>
      ) : (
        <div className="glass-panel rounded-2xl p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold text-cyan-300 flex items-center gap-1.5">
              <Terminal className="w-4 h-4" /> Isolated Python Execution (AST-guarded, 15s limit, temp dir)
            </span>
            <label className="text-xs px-3 py-1.5 rounded-xl border border-cyan-400/35 hover:bg-cyan-500/10 cursor-pointer flex items-center gap-1.5">
              <Upload className="w-3.5 h-3.5" /> {dataset ? dataset.name : "Attach CSV / Excel"}
              <input type="file" accept=".csv,.xlsx,.json" className="hidden" onChange={(e) => setDataset(e.target.files?.[0] || null)} />
            </label>
          </div>
          <textarea
            value={code}
            onChange={(e) => setCode(e.target.value)}
            rows={10}
            spellCheck={false}
            className="w-full rounded-xl bg-[#020817] border border-[var(--border-subtle)] p-3 font-mono text-xs text-slate-100 outline-none"
          />
          <button onClick={runPython} disabled={pyBusy} className="btn-primary px-5 py-2 rounded-xl text-xs flex items-center gap-1.5">
            {pyBusy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />} Execute in Sandbox
          </button>

          {pyRes && (
            <div className="space-y-3 border-t border-[var(--border-subtle)] pt-3">
              <div className="text-[11px] text-[var(--text-muted)]">
                Status: {pyRes.ok ? "OK" : "Error"} • Mode: {pyRes.execution_mode} • {pyRes.duration_ms}ms
              </div>
              {pyRes.stdout && <pre className="bg-[#020817] p-3 rounded-xl text-xs text-emerald-200 overflow-x-auto">{pyRes.stdout}</pre>}
              {pyRes.stderr && <pre className="bg-rose-950/50 border border-rose-500/30 p-3 rounded-xl text-xs text-rose-200 overflow-x-auto">{pyRes.stderr}</pre>}
              {pyRes.charts.length > 0 && (
                <div className="grid sm:grid-cols-2 gap-3">
                  {pyRes.charts.map((c) => (
                    <img key={c.name} src={`data:image/png;base64,${c.data_base64}`} alt={c.name} className="rounded-xl border border-cyan-400/30 bg-white" />
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

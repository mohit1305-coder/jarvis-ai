"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Plug, ShieldAlert, ShieldCheck, XCircle, Zap } from "lucide-react";
import { apiFetch } from "@/services/api";
import type { ApprovalItem, IntegrationItem, ProviderStatus } from "@/lib/types";

export function IntegrationsView({
  integrations,
  onRefresh,
}: {
  integrations: IntegrationItem[];
  onRefresh: () => void;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const [credsDraft, setCredsDraft] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState("");

  async function save(item: IntegrationItem) {
    setNotice(`Verifying ${item.name}...`);
    try {
      const res = await apiFetch<{ verification: { ok: boolean; message: string } }>(
        `/api/integrations/${item.slug}/connect`,
        { method: "POST", body: JSON.stringify({ credentials: credsDraft }) }
      );
      setNotice(res.verification.message);
      setEditing(null);
      setCredsDraft({});
      onRefresh();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Connection error.");
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-5">
      <div>
        <h1 className="text-2xl font-extrabold text-gradient flex items-center gap-2"><Plug className="w-6 h-6 text-cyan-300" /> Integrations</h1>
        <p className="text-xs text-[var(--text-secondary)]">Official API & OAuth connectors encrypted with Fernet. WhatsApp uses Meta Cloud API.</p>
      </div>
      {notice && <div className="text-xs px-3 py-2 rounded-xl bg-cyan-500/10 border border-cyan-400/30 text-cyan-200">{notice}</div>}
      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {integrations.map((item) => (
          <div key={item.id} className="glass-panel rounded-2xl p-5 space-y-3">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-bold text-sm">{item.name}</div>
                <div className="text-[10px] text-[var(--text-muted)]">{item.category} • {item.auth_type}</div>
              </div>
              <span className={`text-[10px] px-2 py-0.5 rounded-full border ${
                item.connected ? "border-emerald-400/40 bg-emerald-500/15 text-emerald-200" : "border-white/15 text-[var(--text-muted)]"
              }`}>
                {item.connected ? "Connected" : "Not Connected"}
              </span>
            </div>
            <p className="text-[11px] text-[var(--text-secondary)]">{item.setup_hint}</p>
            {item.account_label && <div className="text-[11px] text-emerald-300">Account: {item.account_label}</div>}

            {editing === item.slug ? (
              <div className="space-y-2">
                {item.fields.map((f) => (
                  <input
                    key={f}
                    type="password"
                    placeholder={f}
                    value={credsDraft[f] || ""}
                    onChange={(e) => setCredsDraft((p) => ({ ...p, [f]: e.target.value }))}
                    className="input-jarvis w-full rounded-xl px-3 py-2 text-xs"
                  />
                ))}
                <div className="flex gap-2">
                  <button onClick={() => save(item)} className="btn-primary flex-1 py-1.5 rounded-xl text-xs">Save & Verify</button>
                  <button onClick={() => { setEditing(null); setCredsDraft({}); }} className="px-3 py-1.5 rounded-xl bg-white/10 text-xs">Cancel</button>
                </div>
              </div>
            ) : (
              <div className="flex gap-2">
                <button onClick={() => setEditing(item.slug)} className="btn-primary px-3 py-1.5 rounded-xl text-xs">
                  {item.connected ? "Update Token" : "Configure"}
                </button>
                {item.connected && (
                  <button onClick={async () => { await apiFetch(`/api/integrations/${item.slug}`, { method: "DELETE" }); onRefresh(); }} className="px-3 py-1.5 rounded-xl border border-rose-400/35 text-xs text-rose-200">
                    Disconnect
                  </button>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

export function SettingsView({
  providers,
  onRefreshProviders,
}: {
  providers: ProviderStatus[];
  onRefreshProviders: () => void;
}) {
  const [tab, setTab] = useState<"providers" | "approvals" | "audit" | "usage">("providers");
  const [keyDrafts, setKeyDrafts] = useState<Record<string, string>>({});
  const [modelDrafts, setModelDrafts] = useState<Record<string, string>>({});
  const [testResults, setTestResults] = useState<Record<string, { ok: boolean; message: string }>>({});
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [audit, setAudit] = useState<{ id: string; event_type: string; action: string; status: string; created_at: string }[]>([]);
  const [usage, setUsage] = useState<{ total_tokens: number; total_requests: number; breakdown: { provider: string; model: string; total_tokens: number; requests: number }[] } | null>(null);

  useEffect(() => {
    if (tab === "approvals") apiFetch<{ approvals: ApprovalItem[] }>("/api/security/approvals").then((r) => setApprovals(r.approvals)).catch(() => {});
    if (tab === "audit") apiFetch<{ logs: typeof audit }>("/api/security/audit").then((r) => setAudit(r.logs)).catch(() => {});
    if (tab === "usage") apiFetch<typeof usage>("/api/usage").then(setUsage).catch(() => {});
  }, [tab]);

  async function saveProvider(p: ProviderStatus) {
    await apiFetch(`/api/providers/${p.provider}`, {
      method: "PUT",
      body: JSON.stringify({
        api_key: keyDrafts[p.provider] || undefined,
        default_model: modelDrafts[p.provider] || p.default_model,
      }),
    });
    setKeyDrafts((prev) => ({ ...prev, [p.provider]: "" }));
    onRefreshProviders();
    const t = await apiFetch<{ ok: boolean; message: string }>(`/api/providers/${p.provider}/test`, { method: "POST" });
    setTestResults((prev) => ({ ...prev, [p.provider]: t }));
  }

  async function testOnly(provider: string) {
    const t = await apiFetch<{ ok: boolean; message: string }>(`/api/providers/${provider}/test`, { method: "POST" });
    setTestResults((prev) => ({ ...prev, [provider]: t }));
  }

  async function resolveApproval(id: string, decision: "approve" | "reject") {
    await apiFetch(`/api/security/approvals/${id}/resolve`, { method: "POST", body: JSON.stringify({ decision }) });
    const r = await apiFetch<{ approvals: ApprovalItem[] }>("/api/security/approvals");
    setApprovals(r.approvals);
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-gradient">Settings, API Vault & Security</h1>
          <p className="text-xs text-[var(--text-secondary)]">Keys are encrypted at rest with Fernet. Never hardcoded or returned in plaintext.</p>
        </div>
        <div className="flex flex-wrap rounded-xl bg-black/30 p-1 border border-[var(--border-subtle)] text-xs gap-1">
          {[
            { id: "providers", label: "AI Providers" },
            { id: "approvals", label: "Approvals" },
            { id: "audit", label: "Audit Log" },
            { id: "usage", label: "Token Usage" },
          ].map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id as typeof tab)}
              className={`px-3 py-1.5 rounded-lg ${tab === t.id ? "bg-cyan-500/20 text-cyan-200 border border-cyan-400/30" : ""}`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {tab === "providers" && (
        <div className="grid md:grid-cols-2 gap-4">
          {providers.map((p) => {
            const tr = testResults[p.provider];
            return (
              <div key={p.provider} className="glass-panel rounded-2xl p-4 space-y-3">
                <div className="flex items-start justify-between">
                  <div>
                    <div className="font-bold text-sm flex items-center gap-1.5">
                      <KeyRound className="w-3.5 h-3.5 text-cyan-300" /> {p.display_name}
                    </div>
                    <div className="text-[10px] uppercase tracking-wider text-[var(--text-muted)]">{p.category} • {p.key_preview || (p.requires_key ? "No key saved" : "Local")}</div>
                  </div>
                  <span className={`text-[10px] px-2 py-0.5 rounded-full border ${
                    p.configured ? "border-emerald-400/40 bg-emerald-500/15 text-emerald-200" : "border-white/15 text-[var(--text-muted)]"
                  }`}>
                    {p.configured ? "Ready" : "Setup Needed"}
                  </span>
                </div>
                <p className="text-[11px] text-[var(--text-secondary)]">{p.setup_hint}</p>
                {p.requires_key && (
                  <input
                    type="password"
                    value={keyDrafts[p.provider] || ""}
                    onChange={(e) => setKeyDrafts((prev) => ({ ...prev, [p.provider]: e.target.value }))}
                    placeholder="Paste new API key (encrypted on save)"
                    className="input-jarvis w-full rounded-xl px-3 py-2 text-xs"
                  />
                )}
                {p.models.length > 0 && (
                  <input
                    value={modelDrafts[p.provider] ?? p.default_model}
                    onChange={(e) => setModelDrafts((prev) => ({ ...prev, [p.provider]: e.target.value }))}
                    placeholder="Default model"
                    className="input-jarvis w-full rounded-xl px-3 py-2 text-xs"
                  />
                )}
                <div className="flex gap-2">
                  <button onClick={() => saveProvider(p)} className="btn-primary px-3.5 py-1.5 rounded-xl text-xs">Save & Test</button>
                  <button onClick={() => testOnly(p.provider)} className="px-3.5 py-1.5 rounded-xl border border-cyan-400/35 text-xs hover:bg-cyan-500/10 flex items-center gap-1">
                    <Zap className="w-3 h-3" /> Test
                  </button>
                </div>
                {tr && (
                  <div className={`text-[11px] flex items-center gap-1.5 ${tr.ok ? "text-emerald-300" : "text-amber-300"}`}>
                    {tr.ok ? <CheckCircle2 className="w-3.5 h-3.5" /> : <XCircle className="w-3.5 h-3.5" />}
                    <span>{tr.message}</span>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {tab === "approvals" && (
        <div className="space-y-3">
          {approvals.length === 0 ? (
            <div className="glass-panel rounded-2xl p-8 text-center text-xs text-[var(--text-muted)]">No approval requests queued.</div>
          ) : approvals.map((a) => (
            <div key={a.id} className="glass-panel rounded-2xl p-4 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="font-semibold text-sm flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 text-amber-300" /> {a.title}
                </div>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-white/10 uppercase">{a.status}</span>
              </div>
              <pre className="text-[11px] bg-black/30 rounded-xl p-2.5 overflow-x-auto text-[var(--text-secondary)]">
                {JSON.stringify(a.details, null, 2)}
              </pre>
              {a.status === "pending" && (
                <div className="flex gap-2">
                  <button onClick={() => resolveApproval(a.id, "approve")} className="px-4 py-1.5 rounded-xl bg-emerald-500/25 border border-emerald-400/45 text-emerald-100 text-xs font-semibold">Approve & Execute</button>
                  <button onClick={() => resolveApproval(a.id, "reject")} className="px-4 py-1.5 rounded-xl bg-rose-500/20 border border-rose-400/45 text-rose-100 text-xs">Reject</button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "audit" && (
        <div className="glass-panel rounded-2xl p-4 overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-[var(--text-muted)] border-b border-[var(--border-subtle)]">
                <th className="py-2 pr-3">Event</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Time</th>
              </tr>
            </thead>
            <tbody>
              {audit.map((l) => (
                <tr key={l.id} className="border-b border-[var(--border-subtle)]/50">
                  <td className="py-2 pr-3 text-cyan-300 font-medium">{l.event_type}</td>
                  <td className="py-2 pr-3">{l.action}</td>
                  <td className="py-2 pr-3">{l.status}</td>
                  <td className="py-2 text-[var(--text-muted)]">{l.created_at?.replace("T", " ").slice(0, 19)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {tab === "usage" && (
        <div className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="glass-panel rounded-2xl p-5">
              <div className="text-xs text-[var(--text-secondary)]">Total Tokens Recorded</div>
              <div className="text-3xl font-extrabold text-gradient mt-1">{usage?.total_tokens ?? 0}</div>
            </div>
            <div className="glass-panel rounded-2xl p-5">
              <div className="text-xs text-[var(--text-secondary)]">Total LLM Requests</div>
              <div className="text-3xl font-extrabold text-cyan-300 mt-1">{usage?.total_requests ?? 0}</div>
            </div>
          </div>
          <div className="glass-panel rounded-2xl p-4 space-y-2">
            <div className="text-xs font-bold uppercase text-cyan-300 flex items-center gap-1.5"><ShieldCheck className="w-4 h-4" /> By Provider & Model</div>
            {usage?.breakdown.length ? usage.breakdown.map((b, i) => (
              <div key={i} className="flex justify-between text-xs py-1.5 border-b border-[var(--border-subtle)]/40">
                <span>{b.provider} / {b.model}</span>
                <span className="text-cyan-200">{b.total_tokens} tokens ({b.requests} req)</span>
              </div>
            )) : <p className="text-xs text-[var(--text-muted)]">No token usage recorded yet.</p>}
          </div>
        </div>
      )}
    </div>
  );
}

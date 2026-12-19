"use client";

import React from "react";
import { CheckCircle2, Circle, Clock, Plus, Target, Timer, Trophy } from "lucide-react";
import { ResponsiveContainer, AreaChart, Area, XAxis, Tooltip } from "recharts";
import type { IntegrationItem, NavView, ProductivitySummary, TaskItem } from "@/lib/types";

interface RightSidebarProps {
  integrations: IntegrationItem[];
  tasks: TaskItem[];
  productivity: ProductivitySummary | null;
  onToggleTask: (task: TaskItem) => void;
  onNavigate: (view: NavView) => void;
}

const ORDERED_SLUGS = ["gmail", "whatsapp", "slack", "notion", "gcalendar", "github", "linkedin"];

export function RightSidebar({
  integrations,
  tasks,
  productivity,
  onToggleTask,
  onNavigate,
}: RightSidebarProps) {
  const ordered = ORDERED_SLUGS.map(
    (s) =>
      integrations.find((i) => i.slug === s) || {
        id: s,
        slug: s,
        name: s === "gcalendar" ? "Google Calendar" : s.charAt(0).toUpperCase() + s.slice(1),
        connected: false,
      }
  );

  return (
    <aside className="hidden xl:flex flex-col w-[300px] shrink-0 gap-4 p-4 border-l border-[var(--border-subtle)] overflow-y-auto glass-panel">
      {/* 1. Integrations Widget */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-black/20 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
            Integrations
          </h3>
          <span className="text-[10px] text-[var(--text-muted)]">
            {integrations.filter((i) => i.connected).length} connected
          </span>
        </div>
        <div className="space-y-1.5">
          {ordered.map((item) => (
            <button
              key={item.slug}
              onClick={() => onNavigate("integrations")}
              className="w-full flex items-center justify-between px-2.5 py-1.5 rounded-lg hover:bg-white/5 text-xs transition"
            >
              <span className="truncate font-medium">{item.name}</span>
              <span className="flex items-center gap-1.5 text-[10px]">
                <span
                  className={`h-2 w-2 rounded-full ${
                    item.connected
                      ? "bg-emerald-400 shadow-[0_0_8px_#34d399]"
                      : "bg-slate-600"
                  }`}
                />
                <span className={item.connected ? "text-emerald-300" : "text-[var(--text-muted)]"}>
                  {item.connected ? "Live" : "Setup"}
                </span>
              </span>
            </button>
          ))}
        </div>
        <button
          onClick={() => onNavigate("integrations")}
          className="w-full flex items-center justify-center gap-1.5 py-2 rounded-xl border border-dashed border-cyan-400/35 text-xs text-cyan-300 hover:bg-cyan-500/10 transition"
        >
          <Plus className="w-3.5 h-3.5" /> Add New Integration
        </button>
      </section>

      {/* 2. Today's Tasks Widget */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-black/20 p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
            Today&apos;s Tasks
          </h3>
          <button
            onClick={() => onNavigate("tasks")}
            className="text-[11px] text-cyan-300 hover:underline"
          >
            View All
          </button>
        </div>
        {tasks.length === 0 ? (
          <p className="text-xs text-[var(--text-muted)] py-2">
            No tasks scheduled yet. Add one in Tasks.
          </p>
        ) : (
          <div className="space-y-2">
            {tasks.slice(0, 5).map((task) => (
              <button
                key={task.id}
                onClick={() => onToggleTask(task)}
                className="w-full flex items-start gap-2.5 text-left p-2 rounded-xl hover:bg-white/5 transition border border-transparent hover:border-[var(--border-subtle)]"
              >
                {task.completed ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                ) : (
                  <Circle className="w-4 h-4 text-cyan-400/70 shrink-0 mt-0.5" />
                )}
                <div className="min-w-0 flex-1">
                  <div
                    className={`text-xs font-medium truncate ${
                      task.completed ? "line-through text-[var(--text-muted)]" : ""
                    }`}
                  >
                    {task.title}
                  </div>
                  {task.due_time && (
                    <div className="text-[10px] text-[var(--text-muted)] flex items-center gap-1 mt-0.5">
                      <Clock className="w-2.5 h-2.5" /> {task.due_time}
                    </div>
                  )}
                </div>
              </button>
            ))}
          </div>
        )}
      </section>

      {/* 3. Productivity Widget */}
      <section className="rounded-2xl border border-[var(--border-subtle)] bg-black/20 p-4 space-y-3">
        <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">
          Productivity
        </h3>
        <div className="grid grid-cols-3 gap-2 text-center">
          <div className="rounded-xl bg-blue-500/10 border border-blue-400/20 p-2">
            <Trophy className="w-3.5 h-3.5 text-cyan-300 mx-auto mb-1" />
            <div className="text-sm font-bold">{productivity?.tasks_completed ?? 0}</div>
            <div className="text-[9px] text-[var(--text-muted)]">Done</div>
          </div>
          <div className="rounded-xl bg-cyan-500/10 border border-cyan-400/20 p-2">
            <Timer className="w-3.5 h-3.5 text-cyan-300 mx-auto mb-1" />
            <div className="text-sm font-bold">{productivity?.focus_hours ?? 0}h</div>
            <div className="text-[9px] text-[var(--text-muted)]">Focus</div>
          </div>
          <div className="rounded-xl bg-emerald-500/10 border border-emerald-400/20 p-2">
            <Target className="w-3.5 h-3.5 text-emerald-300 mx-auto mb-1" />
            <div className="text-sm font-bold">{productivity?.goals_achieved_percent ?? 0}%</div>
            <div className="text-[9px] text-[var(--text-muted)]">Goals</div>
          </div>
        </div>
        <div className="h-28 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={productivity?.weekly || []}>
              <defs>
                <linearGradient id="jarvisProdGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.5} />
                  <stop offset="95%" stopColor="#22d3ee" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <XAxis
                dataKey="day"
                tick={{ fontSize: 10, fill: "#8ea4c8" }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  background: "#081123",
                  border: "1px solid rgba(34,211,238,0.3)",
                  borderRadius: "8px",
                  fontSize: "11px",
                }}
              />
              <Area
                type="monotone"
                dataKey="tasks"
                stroke="#22d3ee"
                strokeWidth={2}
                fillOpacity={1}
                fill="url(#jarvisProdGrad)"
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>
    </aside>
  );
}

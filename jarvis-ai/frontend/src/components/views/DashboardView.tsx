"use client";

import React from "react";
import {
  Bot,
  Code2,
  Cpu,
  Database,
  Globe,
  Image as ImageIcon,
  Mic,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import { JarvisAvatar } from "@/components/JarvisAvatar";
import type {
  KnowledgeBaseItem,
  NavView,
  ProductivitySummary,
  ProjectItem,
  ProviderStatus,
  UserProfile,
} from "@/lib/types";

interface DashboardViewProps {
  user: UserProfile;
  providers: ProviderStatus[];
  projects: ProjectItem[];
  knowledgeBases: KnowledgeBaseItem[];
  productivity: ProductivitySummary | null;
  onNavigate: (view: NavView) => void;
  onNewChat: () => void;
}

export function DashboardView({
  user,
  providers,
  projects,
  knowledgeBases,
  productivity,
  onNavigate,
  onNewChat,
}: DashboardViewProps) {
  const activeProviders = providers.filter((p) => p.category === "llm" && p.configured).length;
  const totalDocs = knowledgeBases.reduce((sum, kb) => sum + kb.document_count, 0);

  const cards = [
    { label: "Active AI Providers", value: activeProviders, sub: "Ready for routing & fallback", icon: Zap, color: "text-cyan-300" },
    { label: "My Projects", value: projects.length, sub: "Local VS Code workspaces", icon: Code2, color: "text-blue-300" },
    { label: "RAG Documents", value: totalDocs, sub: `Across ${knowledgeBases.length} knowledge bases`, icon: Database, color: "text-emerald-300" },
    { label: "Tasks Completed", value: `${productivity?.tasks_completed ?? 0}/${productivity?.tasks_total ?? 0}`, sub: `${productivity?.goals_achieved_percent ?? 0}% goal completion`, icon: ShieldCheck, color: "text-amber-300" },
  ];

  const launchers: { title: string; desc: string; view: NavView; icon: React.ElementType }[] = [
    { title: "Personal JARVIS Mode", desc: "Wake word 'Hey Jarvis', voice commands & Windows app control.", view: "jarvis", icon: Cpu },
    { title: "AI Coding Assistant", desc: "Scaffold websites, edit multi-file projects, run dev servers.", view: "coding", icon: Code2 },
    { title: "Deep Research", desc: "Multi-step web search with verified citations & PDF export.", view: "research", icon: Globe },
    { title: "AI Agent Orchestrator", desc: "10 specialized agents with human-in-the-loop safety gates.", view: "agents", icon: Bot },
    { title: "Image & Video Studio", desc: "Configure real DALL·E / FLUX / Runway APIs & vision analysis.", view: "image-studio", icon: ImageIcon },
    { title: "Voice Assistant", desc: "English, Hindi & Hinglish STT/TTS with interruptible playback.", view: "voice", icon: Mic },
  ];

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-6">
      <div className="glass-panel glass-glow rounded-3xl p-6 flex flex-col md:flex-row items-center justify-between gap-6">
        <div className="space-y-2 text-center md:text-left">
          <div className="inline-flex items-center gap-1.5 text-[11px] uppercase tracking-widest text-cyan-300 font-semibold">
            <Sparkles className="w-3.5 h-3.5" /> Command Center Online
          </div>
          <h1 className="text-3xl font-extrabold text-gradient">
            Welcome back, {user.name}
          </h1>
          <p className="text-sm text-[var(--text-secondary)] max-w-xl">
            Manage your multi-model AI brain, Windows JARVIS voice assistant, coding workspaces, RAG documents, agents, and productivity from one glassmorphic console.
          </p>
          <div className="flex flex-wrap gap-2.5 pt-2 justify-center md:justify-start">
            <button onClick={onNewChat} className="btn-primary px-4 py-2 rounded-xl text-sm">Start New Chat</button>
            <button onClick={() => onNavigate("jarvis")} className="px-4 py-2 rounded-xl text-sm border border-cyan-400/40 text-cyan-200 hover:bg-cyan-500/15 transition">
              Launch JARVIS Mode
            </button>
          </div>
        </div>
        <JarvisAvatar size="lg" state="idle" />
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className="glass-panel rounded-2xl p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs text-[var(--text-secondary)]">{c.label}</span>
                <Icon className={`w-4 h-4 ${c.color}`} />
              </div>
              <div className="text-2xl font-bold">{c.value}</div>
              <div className="text-[11px] text-[var(--text-muted)]">{c.sub}</div>
            </div>
          );
        })}
      </div>

      <div>
        <h2 className="text-sm font-bold uppercase tracking-wider text-cyan-300 mb-3">Quick Launch Modules</h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {launchers.map((l) => {
            const Icon = l.icon;
            return (
              <button
                key={l.title}
                onClick={() => onNavigate(l.view)}
                className="glass-panel hover:border-cyan-400/45 hover:bg-cyan-500/5 rounded-2xl p-5 text-left space-y-2 transition group"
              >
                <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-blue-600/30 to-cyan-500/20 border border-cyan-400/30 flex items-center justify-center group-hover:scale-105 transition">
                  <Icon className="w-5 h-5 text-cyan-300" />
                </div>
                <div className="font-semibold text-sm">{l.title}</div>
                <p className="text-xs text-[var(--text-secondary)]">{l.desc}</p>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}

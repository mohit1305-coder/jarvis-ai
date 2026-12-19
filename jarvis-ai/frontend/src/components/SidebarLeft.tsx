"use client";

import React, { useState } from "react";
import {
  Bot,
  Calendar,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Code2,
  Cpu,
  FileText,
  FolderKanban,
  Globe,
  History,
  Image as ImageIcon,
  LayoutDashboard,
  LogOut,
  MessageSquarePlus,
  Mic,
  Moon,
  Plug,
  Settings,
  Sun,
  Trash2,
  Video,
  Database,
} from "lucide-react";
import { JarvisAvatar } from "@/components/JarvisAvatar";
import type { ConversationSummary, NavView, UserProfile } from "@/lib/types";

interface SidebarLeftProps {
  activeView: NavView;
  onSelectView: (view: NavView) => void;
  onNewChat: () => void;
  conversations: ConversationSummary[];
  activeConversationId: string | null;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  user: UserProfile;
  theme: "dark" | "light";
  onToggleTheme: () => void;
  onLogout: () => void;
  open: boolean;
  onCloseMobile: () => void;
}

const PRIMARY_ITEMS: { id: NavView; label: string; icon: React.ElementType; badge?: string }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "research", label: "AI Research", icon: Globe },
  { id: "coding", label: "AI Coding Assistant", icon: Code2 },
  { id: "jarvis", label: "JARVIS Mode", icon: Cpu, badge: "LIVE" },
  { id: "agents", label: "AI Agents", icon: Bot },
  { id: "image-studio", label: "Image Studio", icon: ImageIcon },
  { id: "video-studio", label: "Video Studio", icon: Video },
  { id: "voice", label: "Voice Assistant", icon: Mic },
  { id: "projects", label: "My Projects", icon: FolderKanban },
  { id: "knowledge", label: "Knowledge Base", icon: Database },
  { id: "tasks", label: "Tasks", icon: CheckSquare },
  { id: "calendar", label: "Calendar", icon: Calendar },
  { id: "notes", label: "Notes", icon: FileText },
  { id: "integrations", label: "Integrations", icon: Plug },
  { id: "settings", label: "Settings", icon: Settings },
];

export function SidebarLeft({
  activeView,
  onSelectView,
  onNewChat,
  conversations,
  activeConversationId,
  onSelectConversation,
  onDeleteConversation,
  user,
  theme,
  onToggleTheme,
  onLogout,
  open,
  onCloseMobile,
}: SidebarLeftProps) {
  const [historyOpen, setHistoryOpen] = useState(true);

  const pick = (v: NavView) => {
    onSelectView(v);
    onCloseMobile();
  };

  return (
    <aside
      className={`fixed lg:static inset-y-0 left-0 z-40 w-[262px] shrink-0 glass-panel border-r border-[var(--border-subtle)] flex flex-col transition-transform duration-200 ${
        open ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
      }`}
    >
      {/* 1. AI Assistant Logo */}
      <button
        onClick={() => pick("dashboard")}
        className="flex items-center gap-3 px-4 py-4 border-b border-[var(--border-subtle)] text-left"
      >
        <JarvisAvatar size="sm" state="idle" />
        <div className="min-w-0">
          <div className="text-base font-extrabold tracking-widest text-gradient leading-none">
            JARVIS AI
          </div>
          <div className="text-[10px] tracking-wider uppercase text-[var(--text-muted)] mt-1">
            Neural OS • Personal
          </div>
        </div>
      </button>

      {/* Scrollable Navigation */}
      <div className="flex-1 overflow-y-auto px-2.5 py-3 space-y-1">
        {/* 2. New Chat */}
        <button
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className="btn-primary w-full flex items-center justify-center gap-2 py-2.5 rounded-xl text-sm mb-2"
        >
          <MessageSquarePlus className="w-4 h-4" />
          <span>New Chat</span>
        </button>

        {/* 3. Chat History */}
        <div className="mb-2">
          <button
            onClick={() => setHistoryOpen((v) => !v)}
            className="w-full flex items-center justify-between px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)] hover:text-[var(--text-primary)]"
          >
            <span className="flex items-center gap-1.5">
              <History className="w-3.5 h-3.5" /> Chat History
            </span>
            {historyOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
          </button>
          {historyOpen && (
            <div className="space-y-0.5 mt-1 max-h-36 overflow-y-auto pr-1">
              {conversations.length === 0 ? (
                <p className="text-[11px] text-[var(--text-muted)] px-3 py-1">No conversations yet.</p>
              ) : (
                conversations.slice(0, 12).map((c) => {
                  const active = activeView === "chat" && activeConversationId === c.id;
                  return (
                    <div
                      key={c.id}
                      className={`group flex items-center justify-between rounded-lg px-2.5 py-1.5 text-xs cursor-pointer transition ${
                        active
                          ? "bg-cyan-500/20 text-cyan-200 border border-cyan-400/30"
                          : "text-[var(--text-secondary)] hover:bg-white/5"
                      }`}
                    >
                      <button
                        onClick={() => {
                          onSelectConversation(c.id);
                          onCloseMobile();
                        }}
                        className="truncate flex-1 text-left"
                        title={c.title}
                      >
                        {c.title}
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          onDeleteConversation(c.id);
                        }}
                        className="opacity-0 group-hover:opacity-100 p-0.5 hover:text-rose-400 transition"
                        title="Delete conversation"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>

        <div className="border-t border-[var(--border-subtle)] my-2" />

        {/* Items 4 - 18 */}
        {PRIMARY_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeView === item.id;
          return (
            <button
              key={item.id}
              onClick={() => pick(item.id)}
              className={`w-full flex items-center justify-between px-3 py-2 rounded-xl text-[13px] transition ${
                active
                  ? "bg-gradient-to-r from-blue-600/35 to-cyan-500/20 text-cyan-200 border border-cyan-400/35 shadow-[0_0_14px_rgba(34,211,238,0.18)]"
                  : "text-[var(--text-secondary)] hover:bg-white/5 hover:text-[var(--text-primary)] border border-transparent"
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className={`w-4 h-4 shrink-0 ${active ? "text-cyan-300" : ""}`} />
                <span className="truncate">{item.label}</span>
              </span>
              {item.badge && (
                <span className="text-[9px] px-1.5 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300 border border-cyan-400/40 font-semibold">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Bottom Profile + Plan + Theme Toggle */}
      <div className="border-t border-[var(--border-subtle)] p-3 space-y-2.5">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-full bg-gradient-to-br from-blue-500 to-cyan-400 flex items-center justify-center font-bold text-sm text-white shrink-0">
            {(user.name || "U").slice(0, 1).toUpperCase()}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-xs font-semibold truncate">{user.name}</div>
            <div className="text-[10px] text-cyan-300/90 font-medium">{user.plan}</div>
          </div>
          <button
            onClick={onLogout}
            title="Sign out"
            className="p-1.5 rounded-lg hover:bg-rose-500/15 text-[var(--text-muted)] hover:text-rose-400 transition"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>

        <button
          onClick={onToggleTheme}
          className="w-full flex items-center justify-between px-3 py-1.5 rounded-lg border border-[var(--border-subtle)] text-xs text-[var(--text-secondary)] hover:border-cyan-400/40 transition"
        >
          <span>{theme === "dark" ? "Dark Mode" : "Light Mode"}</span>
          {theme === "dark" ? <Moon className="w-3.5 h-3.5 text-cyan-300" /> : <Sun className="w-3.5 h-3.5 text-amber-400" />}
        </button>
      </div>
    </aside>
  );
}

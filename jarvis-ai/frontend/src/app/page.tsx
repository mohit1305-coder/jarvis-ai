"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Menu, RotateCcw, ShieldAlert, Sparkles } from "lucide-react";
import { AuthScreen } from "@/components/AuthScreen";
import { SidebarLeft } from "@/components/SidebarLeft";
import { RightSidebar } from "@/components/RightSidebar";
import { ChatView } from "@/components/views/ChatView";
import { DashboardView } from "@/components/views/DashboardView";
import { JarvisModeView } from "@/components/views/JarvisModeView";
import { ResearchView } from "@/components/views/ResearchView";
import { CodingView } from "@/components/views/CodingView";
import { AgentsView } from "@/components/views/AgentsAndInterpreterView";
import { ImageStudioView, VideoStudioView, VoiceAssistantView } from "@/components/views/MediaStudiosView";
import { KnowledgeView } from "@/components/views/KnowledgeAndMemoryView";
import { CalendarView, NotesView, ProjectsView, TasksView } from "@/components/views/ProductivityViews";
import { IntegrationsView, SettingsView } from "@/components/views/IntegrationsAndSettingsView";
import { apiFetch, getStoredToken, setStoredToken } from "@/services/api";
import type {
  ChatMessage,
  ConversationSummary,
  IntegrationItem,
  KnowledgeBaseItem,
  NavView,
  ProductivitySummary,
  ProjectItem,
  ProviderStatus,
  TaskItem,
  UserProfile,
} from "@/lib/types";

export default function HomePage() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activeView, setActiveView] = useState<NavView>("chat");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [language, setLanguage] = useState<"en" | "hi" | "hinglish">("en");
  const [voiceSpeed, setVoiceSpeed] = useState(1.0);
  const [voiceVolume, setVoiceVolume] = useState(1.0);

  // Data state
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [selectedProvider, setSelectedProvider] = useState("ollama");
  const [selectedModel, setSelectedModel] = useState("qwen3.5:2b");
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [productivity, setProductivity] = useState<ProductivitySummary | null>(null);
  const [integrations, setIntegrations] = useState<IntegrationItem[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBaseItem[]>([]);
  const [emergencyActive, setEmergencyActive] = useState(false);

  const loadWorkspaceData = useCallback(async () => {
    try {
      const [provRes, convRes, taskRes, prodRes, intRes, projRes, kbRes, statusRes] =
        await Promise.all([
          apiFetch<{ providers: ProviderStatus[] }>("/api/providers"),
          apiFetch<{ conversations: ConversationSummary[] }>("/api/conversations"),
          apiFetch<{ tasks: TaskItem[] }>("/api/tasks"),
          apiFetch<ProductivitySummary>("/api/productivity/summary"),
          apiFetch<{ integrations: IntegrationItem[] }>("/api/integrations"),
          apiFetch<{ projects: ProjectItem[] }>("/api/projects"),
          apiFetch<{ knowledge_bases: KnowledgeBaseItem[] }>("/api/knowledge-bases"),
          apiFetch<{ emergency: { emergency_active: boolean } }>("/api/jarvis/status"),
        ]);
      setProviders(provRes.providers);
      const firstReady = provRes.providers.find((p) => p.category === "llm" && p.configured);
      if (firstReady && !provRes.providers.some((p) => p.provider === selectedProvider && p.configured)) {
        setSelectedProvider(firstReady.provider);
        setSelectedModel(firstReady.default_model);
      }
      setConversations(convRes.conversations);
      setTasks(taskRes.tasks);
      setProductivity(prodRes);
      setIntegrations(intRes.integrations);
      setProjects(projRes.projects);
      setKnowledgeBases(kbRes.knowledge_bases);
      setEmergencyActive(statusRes.emergency.emergency_active);
    } catch {
      // ignore transient reload errors
    }
  }, [selectedProvider]);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setCheckingAuth(false);
      return;
    }
    apiFetch<{ user: UserProfile }>("/api/auth/me")
      .then((res) => {
        setUser(res.user);
        setTheme(res.user.theme || "dark");
        setLanguage(res.user.preferred_language || "en");
        setVoiceSpeed(res.user.voice_speed || 1.0);
        setVoiceVolume(res.user.voice_volume ?? 1.0);
      })
      .catch(() => setStoredToken(""))
      .finally(() => setCheckingAuth(false));
  }, []);

  useEffect(() => {
    if (user) loadWorkspaceData();
  }, [user, loadWorkspaceData]);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "light") root.classList.add("light");
    else root.classList.remove("light");
  }, [theme]);

  async function selectConversation(id: string) {
    const res = await apiFetch<{ messages: ChatMessage[] }>(`/api/conversations/${id}`);
    setActiveConvId(id);
    setMessages(res.messages);
    setActiveView("chat");
  }

  async function deleteConversation(id: string) {
    await apiFetch(`/api/conversations/${id}`, { method: "DELETE" });
    if (activeConvId === id) {
      setActiveConvId(null);
      setMessages([]);
    }
    setConversations((prev) => prev.filter((c) => c.id !== id));
  }

  function handleNewChat() {
    setActiveConvId(null);
    setMessages([]);
    setActiveView("chat");
  }

  async function toggleTask(t: TaskItem) {
    await apiFetch(`/api/tasks/${t.id}`, {
      method: "PATCH",
      body: JSON.stringify({ completed: !t.completed }),
    });
    const [taskRes, prodRes] = await Promise.all([
      apiFetch<{ tasks: TaskItem[] }>("/api/tasks"),
      apiFetch<ProductivitySummary>("/api/productivity/summary"),
    ]);
    setTasks(taskRes.tasks);
    setProductivity(prodRes);
  }

  async function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    apiFetch("/api/auth/profile", { method: "PATCH", body: JSON.stringify({ theme: next }) }).catch(() => {});
  }

  async function updateLanguage(lang: "en" | "hi" | "hinglish") {
    setLanguage(lang);
    apiFetch("/api/auth/profile", { method: "PATCH", body: JSON.stringify({ preferred_language: lang }) }).catch(() => {});
  }

  async function updateVoiceSettings(speed: number, vol: number) {
    setVoiceSpeed(speed);
    setVoiceVolume(vol);
    apiFetch("/api/auth/profile", { method: "PATCH", body: JSON.stringify({ voice_speed: speed, voice_volume: vol }) }).catch(() => {});
  }

  async function triggerEmergencyStop() {
    await apiFetch("/api/jarvis/stop", { method: "POST" }).catch(() => {});
    setEmergencyActive(true);
  }

  async function resetEmergency() {
    await apiFetch("/api/jarvis/reset", { method: "POST" }).catch(() => {});
    setEmergencyActive(false);
  }

  async function handleLogout() {
    await apiFetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    setStoredToken("");
    setUser(null);
  }

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center text-cyan-300 text-sm">
        Initializing JARVIS AI...
      </div>
    );
  }

  if (!user) {
    return (
      <AuthScreen
        onAuthenticated={(u) => {
          setUser(u);
          setTheme(u.theme || "dark");
          setLanguage(u.preferred_language || "en");
        }}
      />
    );
  }

  const llmProviders = providers.filter((p) => p.category === "llm");
  const showRightSidebar = activeView === "chat" || activeView === "dashboard";

  return (
    <div className="h-screen w-screen flex overflow-hidden">
      {/* Mobile Sidebar Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 bg-black/60 z-30 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <SidebarLeft
        activeView={activeView}
        onSelectView={setActiveView}
        onNewChat={handleNewChat}
        conversations={conversations}
        activeConversationId={activeConvId}
        onSelectConversation={selectConversation}
        onDeleteConversation={deleteConversation}
        user={user}
        theme={theme}
        onToggleTheme={toggleTheme}
        onLogout={handleLogout}
        open={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      {/* Center Main Column */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Top Command Header */}
        <header className="glass-panel border-b border-[var(--border-subtle)] px-4 py-2.5 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-1.5 rounded-lg hover:bg-white/10"
              aria-label="Open menu"
            >
              <Menu className="w-5 h-5" />
            </button>

            <div className="flex items-center gap-1.5 rounded-xl border border-[var(--border-subtle)] bg-black/25 px-2.5 py-1.5 text-xs">
              <Sparkles className="w-3.5 h-3.5 text-cyan-300 shrink-0" />
              <select
                value={selectedProvider}
                onChange={(e) => {
                  const p = llmProviders.find((item) => item.provider === e.target.value);
                  setSelectedProvider(e.target.value);
                  if (p) setSelectedModel(p.default_model);
                }}
                className="bg-transparent outline-none text-xs font-medium"
              >
                {llmProviders.map((p) => (
                  <option key={p.provider} value={p.provider} className="bg-slate-900">
                    {p.display_name} {p.configured ? "●" : "(setup)"}
                  </option>
                ))}
              </select>
              <span className="text-[var(--text-muted)]">/</span>
              <input
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                className="bg-transparent outline-none text-xs w-28 sm:w-36 text-cyan-200 font-mono"
                title="Active model identifier"
              />
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Language Switcher */}
            <div className="hidden sm:flex rounded-xl border border-[var(--border-subtle)] bg-black/25 p-0.5 text-[11px]">
              {(["en", "hi", "hinglish"] as const).map((lang) => (
                <button
                  key={lang}
                  onClick={() => updateLanguage(lang)}
                  className={`px-2 py-1 rounded-lg uppercase font-semibold transition ${
                    language === lang ? "bg-cyan-500/25 text-cyan-200" : "text-[var(--text-muted)] hover:text-white"
                  }`}
                >
                  {lang === "hinglish" ? "HING" : lang}
                </button>
              ))}
            </div>

            {/* Emergency Stop Button */}
            {emergencyActive ? (
              <button
                onClick={resetEmergency}
                className="px-3 py-1.5 rounded-xl bg-emerald-500/20 border border-emerald-400/50 text-emerald-200 text-xs font-semibold flex items-center gap-1.5"
              >
                <RotateCcw className="w-3.5 h-3.5" /> Resume
              </button>
            ) : (
              <button
                onClick={triggerEmergencyStop}
                className="px-3 py-1.5 rounded-xl bg-rose-600/25 border border-rose-500/50 text-rose-200 hover:bg-rose-600/40 text-xs font-semibold flex items-center gap-1.5 transition"
                title="Immediately stop all active voice, stream, and automation processes"
              >
                <ShieldAlert className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">STOP JARVIS</span>
              </button>
            )}
          </div>
        </header>

        {/* Active View */}
        {activeView === "chat" && (
          <ChatView
            user={user}
            providers={providers}
            knowledgeBases={knowledgeBases}
            conversationId={activeConvId}
            messages={messages}
            setMessages={setMessages}
            onConversationCreated={(id) => {
              setActiveConvId(id);
              loadWorkspaceData();
            }}
            onNavigate={setActiveView}
            selectedProvider={selectedProvider}
            selectedModel={selectedModel}
            language={language}
          />
        )}
        {activeView === "dashboard" && (
          <DashboardView
            user={user}
            providers={providers}
            projects={projects}
            knowledgeBases={knowledgeBases}
            productivity={productivity}
            onNavigate={setActiveView}
            onNewChat={handleNewChat}
          />
        )}
        {activeView === "jarvis" && (
          <JarvisModeView
            language={language}
            voiceSpeed={voiceSpeed}
            voiceVolume={voiceVolume}
            onEmergencyChanged={setEmergencyActive}
          />
        )}
        {activeView === "research" && <ResearchView />}
        {activeView === "coding" && (
          <CodingView projects={projects} onRefreshProjects={loadWorkspaceData} />
        )}
        {activeView === "agents" && <AgentsView />}
        {activeView === "image-studio" && <ImageStudioView onNavigate={setActiveView} />}
        {activeView === "video-studio" && <VideoStudioView onNavigate={setActiveView} />}
        {activeView === "voice" && (
          <VoiceAssistantView
            language={language}
            onLanguageChange={updateLanguage}
            voiceSpeed={voiceSpeed}
            voiceVolume={voiceVolume}
            onVoiceSettingsChange={updateVoiceSettings}
          />
        )}
        {activeView === "projects" && <ProjectsView projects={projects} onNavigate={setActiveView} />}
        {activeView === "knowledge" && (
          <KnowledgeView knowledgeBases={knowledgeBases} onRefresh={loadWorkspaceData} />
        )}
        {activeView === "tasks" && <TasksView tasks={tasks} onRefresh={loadWorkspaceData} />}
        {activeView === "calendar" && <CalendarView />}
        {activeView === "notes" && <NotesView />}
        {activeView === "integrations" && (
          <IntegrationsView integrations={integrations} onRefresh={loadWorkspaceData} />
        )}
        {activeView === "settings" && (
          <SettingsView providers={providers} onRefreshProviders={loadWorkspaceData} />
        )}
      </div>

      {/* Right Sidebar Widgets */}
      {showRightSidebar && (
        <RightSidebar
          integrations={integrations}
          tasks={tasks}
          productivity={productivity}
          onToggleTask={toggleTask}
          onNavigate={setActiveView}
        />
      )}
    </div>
  );
}

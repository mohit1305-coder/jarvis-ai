"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Brain,
  Check,
  Code2,
  Copy,
  Cpu,
  Edit3,
  Globe,
  Image as ImageIcon,
  Lightbulb,
  Mic,
  MicOff,
  MoreHorizontal,
  Paperclip,
  RefreshCw,
  Send,
  Square,
  Sparkles,
  X,
  Database,
  ExternalLink,
} from "lucide-react";
import { JarvisAvatar } from "@/components/JarvisAvatar";
import { MarkdownRenderer } from "@/components/MarkdownRenderer";
import { apiFetch, streamChatSSE } from "@/services/api";
import type {
  ChatMessage,
  Citation,
  KnowledgeBaseItem,
  NavView,
  ProviderStatus,
  UserProfile,
} from "@/lib/types";

interface ChatViewProps {
  user: UserProfile;
  providers: ProviderStatus[];
  knowledgeBases: KnowledgeBaseItem[];
  conversationId: string | null;
  messages: ChatMessage[];
  setMessages: React.Dispatch<React.SetStateAction<ChatMessage[]>>;
  onConversationCreated: (id: string) => void;
  onNavigate: (view: NavView) => void;
  selectedProvider: string;
  selectedModel: string;
  language: "en" | "hi" | "hinglish";
}

interface SpeechRecognitionLike {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((ev: { results: ArrayLike<{ 0: { transcript: string } }> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
}

export function ChatView({
  user,
  providers,
  knowledgeBases,
  conversationId,
  messages,
  setMessages,
  onConversationCreated,
  onNavigate,
  selectedProvider,
  selectedModel,
  language,
}: ChatViewProps) {
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamId, setStreamId] = useState<string | null>(null);
  const [useWebSearch, setUseWebSearch] = useState(false);
  const [useMemory, setUseMemory] = useState(true);
  const [selectedKbId, setSelectedKbId] = useState<string>("");
  const [attachments, setAttachments] = useState<{ name: string; size: number; type: string }[]>([]);
  const [imagesB64, setImagesB64] = useState<{ mime_type: string; data: string; name: string }[]>([]);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingText, setEditingText] = useState("");
  const [listening, setListening] = useState(false);
  const [showMoreTools, setShowMoreTools] = useState(false);
  const [statusBanner, setStatusBanner] = useState("");

  const abortRef = useRef<AbortController | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const recogRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const greetingHour = new Date().getHours();
  const timeGreeting =
    greetingHour < 12 ? "Good Morning" : greetingHour < 17 ? "Good Afternoon" : "Good Evening";

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files || []);
    if (!files.length) return;
    for (const file of files) {
      if (file.type.startsWith("image/")) {
        const reader = new FileReader();
        reader.onload = () => {
          const raw = String(reader.result || "");
          const base64 = raw.includes(",") ? raw.split(",")[1] : raw;
          setImagesB64((prev) => [...prev, { mime_type: file.type, data: base64, name: file.name }]);
          setAttachments((prev) => [...prev, { name: file.name, size: file.size, type: file.type }]);
        };
        reader.readAsDataURL(file);
      } else {
        // Upload document directly into selected/default knowledge base for instant RAG!
        const targetKb = selectedKbId || knowledgeBases[0]?.id;
        if (targetKb) {
          try {
            setStatusBanner(`Indexing ${file.name} into Knowledge Base...`);
            const fd = new FormData();
            fd.append("file", file);
            await apiFetch(`/api/knowledge-bases/${targetKb}/upload`, {
              method: "POST",
              body: fd,
            });
            setSelectedKbId(targetKb);
            setAttachments((prev) => [...prev, { name: file.name, size: file.size, type: file.type }]);
            setStatusBanner(`Indexed ${file.name} for RAG Q&A with citations.`);
          } catch (err) {
            setStatusBanner(err instanceof Error ? err.message : "Upload failed.");
          }
        } else {
          setStatusBanner("Create a Knowledge Base first to attach documents.");
        }
      }
    }
    e.target.value = "";
  }

  function toggleVoiceInput() {
    if (listening && recogRef.current) {
      recogRef.current.stop();
      setListening(false);
      return;
    }
    const w = window as unknown as {
      SpeechRecognition?: new () => SpeechRecognitionLike;
      webkitSpeechRecognition?: new () => SpeechRecognitionLike;
    };
    const Recog = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Recog) {
      setStatusBanner("Voice input uses Web Speech API (Chrome/Edge). Type your command or use the desktop app.");
      return;
    }
    const r = new Recog();
    r.lang = language === "hi" ? "hi-IN" : "en-IN";
    r.continuous = false;
    r.interimResults = false;
    r.onresult = (ev) => {
      const last = ev.results[ev.results.length - 1];
      const text = last?.[0]?.transcript || "";
      if (text) setInput((prev) => (prev ? `${prev} ${text}` : text));
    };
    r.onerror = () => setListening(false);
    r.onend = () => setListening(false);
    recogRef.current = r;
    setListening(true);
    r.start();
  }

  async function sendMessage(overrideText?: string, webOverride?: boolean) {
    const text = (overrideText ?? input).trim();
    if (!text || streaming) return;
    setInput("");
    setStatusBanner("");

    const tempUserId = `tmp_u_${Date.now()}`;
    const tempAiId = `tmp_a_${Date.now()}`;
    const currentAttachments = [...attachments];
    const currentImages = [...imagesB64];
    setAttachments([]);
    setImagesB64([]);

    setMessages((prev) => [
      ...prev,
      {
        id: tempUserId,
        conversation_id: conversationId || "",
        role: "user",
        content: text,
        attachments: currentAttachments,
      },
      {
        id: tempAiId,
        conversation_id: conversationId || "",
        role: "assistant",
        content: "",
        reasoning: "",
        provider: selectedProvider,
        model: selectedModel,
        citations: [],
      },
    ]);

    setStreaming(true);
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      await streamChatSSE(
        {
          conversation_id: conversationId,
          message: text,
          provider: selectedProvider,
          model: selectedModel,
          language,
          mode: "chat",
          use_web_search: webOverride ?? useWebSearch,
          use_memory: useMemory,
          knowledge_base_id: selectedKbId || null,
          attachments: currentAttachments,
          images_b64: currentImages.map(({ mime_type, data }) => ({ mime_type, data })),
          enable_fallback: true,
        },
        (ev) => {
          if (ev.event === "start") {
            setStreamId(String(ev.data.stream_id || ""));
            const cid = String(ev.data.conversation_id || "");
            if (cid && cid !== conversationId) onConversationCreated(cid);
          } else if (ev.event === "meta") {
            setStatusBanner(String(ev.data.text || ""));
          } else if (ev.event === "citations") {
            const cits = (ev.data.citations || []) as Citation[];
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAiId ? { ...m, citations: cits } : m))
            );
          } else if (ev.event === "reasoning") {
            const chunk = String(ev.data.text || "");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAiId ? { ...m, reasoning: (m.reasoning || "") + chunk } : m
              )
            );
          } else if (ev.event === "token") {
            const chunk = String(ev.data.text || "");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAiId
                  ? {
                      ...m,
                      content: m.content + chunk,
                      provider: String(ev.data.provider || m.provider),
                      model: String(ev.data.model || m.model),
                    }
                  : m
              )
            );
          } else if (ev.event === "error") {
            const errText = String(ev.data.text || "Provider error.");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAiId && !m.content ? { ...m, content: `⚠️ ${errText}` } : m
              )
            );
          } else if (ev.event === "done") {
            const finalMsg = ev.data.message as unknown as ChatMessage | undefined;
            if (finalMsg?.id) {
              setMessages((prev) => prev.map((m) => (m.id === tempAiId ? finalMsg : m)));
            }
          }
        },
        controller.signal
      );
    } catch (err) {
      if ((err as Error).name !== "AbortError") {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === tempAiId
              ? { ...m, content: m.content || `⚠️ ${err instanceof Error ? err.message : "Stream error"}` }
              : m
          )
        );
      }
    } finally {
      setStreaming(false);
      setStreamId(null);
      abortRef.current = null;
    }
  }

  async function stopGeneration() {
    if (streamId) {
      apiFetch(`/api/chat/stop/${streamId}`, { method: "POST" }).catch(() => {});
    }
    abortRef.current?.abort();
    setStreaming(false);
  }

  async function copyMessage(id: string, text: string) {
    await navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  }

  function regenerateLast() {
    const lastUser = [...messages].reverse().find((m) => m.role === "user");
    if (lastUser) sendMessage(lastUser.content);
  }

  async function saveEditedMessage(msg: ChatMessage) {
    if (!editingText.trim()) return;
    if (!msg.id.startsWith("tmp_")) {
      await apiFetch(`/api/messages/${msg.id}`, {
        method: "PATCH",
        body: JSON.stringify({ content: editingText.trim() }),
      }).catch(() => {});
    }
    setMessages((prev) => prev.map((m) => (m.id === msg.id ? { ...m, content: editingText.trim() } : m)));
    setEditingId(null);
    sendMessage(editingText.trim());
  }

  const configuredCount = providers.filter((p) => p.category === "llm" && p.configured).length;

  return (
    <div className="flex-1 flex flex-col min-h-0 h-full">
      {/* Main Message Area */}
      <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-5 space-y-5">
        {messages.length === 0 ? (
          <div className="max-w-3xl mx-auto flex flex-col items-center justify-center text-center pt-6 pb-8 space-y-6">
            <JarvisAvatar size="xl" state={listening ? "listening" : "idle"} />
            <div className="space-y-2">
              <p className="text-xs uppercase tracking-[0.28em] text-cyan-300/80 font-semibold">
                Neural Command Ready • {configuredCount} provider{configuredCount === 1 ? "" : "s"} active
              </p>
              <h1 className="text-3xl sm:text-4xl font-extrabold text-gradient">
                {timeGreeting}, {user.name}
              </h1>
              <p className="text-sm text-[var(--text-secondary)] max-w-xl mx-auto">
                Ask me anything in English, Hindi, or Hinglish. Launch apps, build full websites, search the web with citations, or analyze your uploaded documents.
              </p>
            </div>

            {/* Quick Action Buttons */}
            <div className="flex flex-wrap items-center justify-center gap-2.5 max-w-2xl">
              <button
                onClick={() => {
                  setUseWebSearch(true);
                  setInput("Search the latest AI engineering breakthroughs this week with sources.");
                }}
                className="glass-panel hover:border-cyan-400/50 px-3.5 py-2 rounded-full text-xs flex items-center gap-2 transition"
              >
                <Globe className="w-3.5 h-3.5 text-cyan-300" /> Smart Search
              </button>
              <button
                onClick={() => onNavigate("image-studio")}
                className="glass-panel hover:border-cyan-400/50 px-3.5 py-2 rounded-full text-xs flex items-center gap-2 transition"
              >
                <ImageIcon className="w-3.5 h-3.5 text-blue-300" /> Generate Image
              </button>
              <button
                onClick={() => onNavigate("research")}
                className="glass-panel hover:border-cyan-400/50 px-3.5 py-2 rounded-full text-xs flex items-center gap-2 transition"
              >
                <Sparkles className="w-3.5 h-3.5 text-cyan-300" /> Deep Research
              </button>
              <button
                onClick={() => setInput("Brainstorm 5 SaaS product ideas I can build with Next.js + FastAPI.")}
                className="glass-panel hover:border-cyan-400/50 px-3.5 py-2 rounded-full text-xs flex items-center gap-2 transition"
              >
                <Lightbulb className="w-3.5 h-3.5 text-amber-300" /> Brainstorm
              </button>
              <button
                onClick={() => onNavigate("coding")}
                className="glass-panel hover:border-cyan-400/50 px-3.5 py-2 rounded-full text-xs flex items-center gap-2 transition"
              >
                <Code2 className="w-3.5 h-3.5 text-emerald-300" /> Code Assistant
              </button>
              <button
                onClick={() => onNavigate("jarvis")}
                className="glass-panel border-cyan-400/40 bg-cyan-500/10 hover:bg-cyan-500/20 px-3.5 py-2 rounded-full text-xs flex items-center gap-2 text-cyan-200 transition"
              >
                <Cpu className="w-3.5 h-3.5 text-cyan-300" /> JARVIS Mode
              </button>
              <button
                onClick={() => setShowMoreTools((v) => !v)}
                className="glass-panel hover:border-cyan-400/50 px-3.5 py-2 rounded-full text-xs flex items-center gap-1.5 transition"
              >
                <MoreHorizontal className="w-3.5 h-3.5" /> More Tools
              </button>
            </div>

            {showMoreTools && (
              <div className="glass-panel rounded-2xl p-3 flex flex-wrap justify-center gap-2 text-xs">
                <button onClick={() => onNavigate("agents")} className="px-3 py-1.5 rounded-lg hover:bg-white/10">AI Agents</button>
                <button onClick={() => onNavigate("knowledge")} className="px-3 py-1.5 rounded-lg hover:bg-white/10">Upload PDF / RAG</button>
                <button onClick={() => onNavigate("video-studio")} className="px-3 py-1.5 rounded-lg hover:bg-white/10">Video Studio</button>
                <button onClick={() => onNavigate("voice")} className="px-3 py-1.5 rounded-lg hover:bg-white/10">Voice Assistant</button>
                <button onClick={() => onNavigate("projects")} className="px-3 py-1.5 rounded-lg hover:bg-white/10">My Projects</button>
              </div>
            )}
          </div>
        ) : (
          <div className="max-w-3xl mx-auto space-y-4">
            {messages.map((msg) => {
              const isUser = msg.role === "user";
              return (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
                >
                  {!isUser && <JarvisAvatar size="sm" state={streaming ? "thinking" : "idle"} className="mt-1 shrink-0" />}
                  <div
                    className={`max-w-[85%] rounded-2xl p-4 space-y-2 ${
                      isUser
                        ? "bg-gradient-to-br from-blue-600/35 to-cyan-600/20 border border-cyan-400/30"
                        : "glass-panel"
                    }`}
                  >
                    {msg.attachments && msg.attachments.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {msg.attachments.map((a, idx) => (
                          <span key={idx} className="text-[11px] px-2 py-0.5 rounded-full bg-white/10 border border-white/15">
                            📎 {a.name}
                          </span>
                        ))}
                      </div>
                    )}

                    {editingId === msg.id ? (
                      <div className="space-y-2">
                        <textarea
                          value={editingText}
                          onChange={(e) => setEditingText(e.target.value)}
                          rows={3}
                          className="input-jarvis w-full rounded-xl p-2 text-sm"
                        />
                        <div className="flex gap-2 justify-end">
                          <button onClick={() => setEditingId(null)} className="text-xs px-3 py-1 rounded-lg bg-white/10">Cancel</button>
                          <button onClick={() => saveEditedMessage(msg)} className="text-xs px-3 py-1 rounded-lg btn-primary">Save & Resend</button>
                        </div>
                      </div>
                    ) : isUser ? (
                      <p className="text-sm whitespace-pre-wrap">{msg.content}</p>
                    ) : (
                      <>
                        {msg.reasoning && (
                          <details className="rounded-xl bg-black/30 border border-blue-400/20 px-3 py-2 text-xs text-blue-200/80">
                            <summary className="cursor-pointer font-semibold flex items-center gap-1.5">
                              <Brain className="w-3.5 h-3.5 text-cyan-300" /> Reasoning Trace
                            </summary>
                            <p className="mt-1.5 whitespace-pre-wrap">{msg.reasoning}</p>
                          </details>
                        )}
                        {msg.content ? (
                          <MarkdownRenderer content={msg.content} />
                        ) : (
                          <div className="flex items-center gap-2 text-xs text-cyan-300">
                            <span className="h-2 w-2 rounded-full bg-cyan-400 animate-ping" />
                            Thinking...
                          </div>
                        )}
                      </>
                    )}

                    {/* Citations */}
                    {msg.citations && msg.citations.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-2 border-t border-[var(--border-subtle)]">
                        {msg.citations.map((c) =>
                          c.url ? (
                            <a
                              key={c.index}
                              href={c.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-[10px] px-2 py-1 rounded-full bg-cyan-500/10 border border-cyan-400/30 text-cyan-200 flex items-center gap-1 hover:bg-cyan-500/20"
                            >
                              [{c.index}] {c.title.slice(0, 28)} <ExternalLink className="w-2.5 h-2.5" />
                            </a>
                          ) : (
                            <span
                              key={c.index}
                              className="text-[10px] px-2 py-1 rounded-full bg-blue-500/10 border border-blue-400/30 text-blue-200"
                              title={c.snippet}
                            >
                              [{c.index}] {c.title} ({c.section})
                            </span>
                          )
                        )}
                      </div>
                    )}

                    {/* Message Actions */}
                    <div className="flex items-center justify-between pt-1 text-[11px] text-[var(--text-muted)]">
                      <span>
                        {!isUser && msg.model ? `${msg.provider} / ${msg.model}` : ""}
                        {!isUser && msg.completion_tokens ? ` • ${msg.completion_tokens} tok` : ""}
                      </span>
                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => copyMessage(msg.id, msg.content)}
                          className="p-1 rounded hover:bg-white/10 hover:text-cyan-300"
                          title="Copy"
                        >
                          {copiedId === msg.id ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                        </button>
                        {isUser && (
                          <button
                            onClick={() => {
                              setEditingId(msg.id);
                              setEditingText(msg.content);
                            }}
                            className="p-1 rounded hover:bg-white/10 hover:text-cyan-300"
                            title="Edit message"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                        )}
                        {!isUser && (
                          <button
                            onClick={regenerateLast}
                            className="p-1 rounded hover:bg-white/10 hover:text-cyan-300"
                            title="Regenerate response"
                          >
                            <RefreshCw className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
            <div ref={endRef} />
          </div>
        )}
      </div>

      {/* Composer */}
      <div className="px-4 sm:px-6 pb-4 pt-2">
        <div className="max-w-3xl mx-auto space-y-2">
          {statusBanner && (
            <div className="flex items-center justify-between text-xs px-3 py-1.5 rounded-xl bg-cyan-500/10 border border-cyan-400/30 text-cyan-200">
              <span>{statusBanner}</span>
              <button onClick={() => setStatusBanner("")}><X className="w-3.5 h-3.5" /></button>
            </div>
          )}

          {/* Toggle Pills */}
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <button
              onClick={() => setUseWebSearch((v) => !v)}
              className={`px-2.5 py-1 rounded-full border flex items-center gap-1 transition ${
                useWebSearch
                  ? "bg-cyan-500/20 border-cyan-400/50 text-cyan-200"
                  : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
              }`}
            >
              <Globe className="w-3 h-3" /> Web Search
            </button>
            <button
              onClick={() => setUseMemory((v) => !v)}
              className={`px-2.5 py-1 rounded-full border flex items-center gap-1 transition ${
                useMemory
                  ? "bg-blue-500/20 border-blue-400/50 text-blue-200"
                  : "border-[var(--border-subtle)] text-[var(--text-secondary)]"
              }`}
            >
              <Brain className="w-3 h-3" /> Memory
            </button>
            <div className="flex items-center gap-1 px-2 py-0.5 rounded-full border border-[var(--border-subtle)] bg-black/20">
              <Database className="w-3 h-3 text-cyan-300" />
              <select
                value={selectedKbId}
                onChange={(e) => setSelectedKbId(e.target.value)}
                className="bg-transparent text-[11px] outline-none"
              >
                <option value="" className="bg-slate-900">No RAG KB</option>
                {knowledgeBases.map((kb) => (
                  <option key={kb.id} value={kb.id} className="bg-slate-900">
                    KB: {kb.name} ({kb.document_count})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {attachments.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {attachments.map((a, i) => (
                <span key={i} className="text-[11px] px-2.5 py-1 rounded-full bg-cyan-500/15 border border-cyan-400/30 flex items-center gap-1.5">
                  📎 {a.name}
                  <button
                    onClick={() => {
                      setAttachments((p) => p.filter((_, idx) => idx !== i));
                      setImagesB64((p) => p.filter((im) => im.name !== a.name));
                    }}
                  >
                    <X className="w-3 h-3" />
                  </button>
                </span>
              ))}
            </div>
          )}

          {/* Input Box */}
          <div className="glass-panel glass-glow rounded-2xl p-2 flex items-end gap-2">
            <input
              ref={fileRef}
              type="file"
              multiple
              accept=".pdf,.docx,.txt,.md,.csv,.xlsx,.pptx,.json,image/*"
              className="hidden"
              onChange={handleFileChange}
            />
            <button
              onClick={() => fileRef.current?.click()}
              className="p-2.5 rounded-xl hover:bg-white/10 text-[var(--text-secondary)] hover:text-cyan-300 transition"
              title="Attach files or images"
            >
              <Paperclip className="w-4 h-4" />
            </button>
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  sendMessage();
                }
              }}
              rows={1}
              placeholder="Ask JARVIS anything in English, Hindi, or Hinglish..."
              className="flex-1 bg-transparent resize-none outline-none text-sm py-2.5 max-h-36"
            />
            <button
              onClick={toggleVoiceInput}
              className={`p-2.5 rounded-xl transition ${
                listening
                  ? "bg-emerald-500/25 text-emerald-300 animate-pulse border border-emerald-400/40"
                  : "hover:bg-white/10 text-[var(--text-secondary)] hover:text-cyan-300"
              }`}
              title={listening ? "Stop voice input" : "Start voice input"}
            >
              {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
            </button>
            {streaming ? (
              <button
                onClick={stopGeneration}
                className="p-2.5 rounded-xl bg-rose-500/25 border border-rose-400/50 text-rose-200 hover:bg-rose-500/35 transition"
                title="Stop generation"
              >
                <Square className="w-4 h-4 fill-current" />
              </button>
            ) : (
              <button
                onClick={() => sendMessage()}
                disabled={!input.trim()}
                className="btn-primary p-2.5 rounded-xl"
                title="Send message"
              >
                <Send className="w-4 h-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

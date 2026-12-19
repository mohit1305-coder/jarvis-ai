"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  Camera,
  Chrome,
  Code2,
  Cpu,
  FolderOpen,
  FolderPlus,
  Mic,
  MicOff,
  Play,
  RotateCcw,
  Send,
  ShieldAlert,
  Square,
  Terminal,
  Volume2,
  VolumeX,
} from "lucide-react";
import { JarvisAvatar } from "@/components/JarvisAvatar";
import { apiFetch } from "@/services/api";

interface JarvisModeViewProps {
  language: "en" | "hi" | "hinglish";
  voiceSpeed: number;
  voiceVolume: number;
  onEmergencyChanged: (active: boolean) => void;
}

interface LogEntry {
  ts: string;
  speaker: "user" | "jarvis" | "system";
  text: string;
  intent?: string;
}

interface SpeechRecog {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  start: () => void;
  stop: () => void;
  onresult: ((e: { results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
  onend: (() => void) | null;
  onerror: (() => void) | null;
}

export function JarvisModeView({
  language,
  voiceSpeed,
  voiceVolume,
  onEmergencyChanged,
}: JarvisModeViewProps) {
  const [command, setCommand] = useState("");
  const [busy, setBusy] = useState(false);
  const [wakeEnabled, setWakeEnabled] = useState(false);
  const [listening, setListening] = useState(false);
  const [micMuted, setMicMuted] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [emergencyActive, setEmergencyActive] = useState(false);
  const [bridgeInfo, setBridgeInfo] = useState<string>("Checking desktop bridge...");
  const [screenshot, setScreenshot] = useState<string>("");
  const [logs, setLogs] = useState<LogEntry[]>([
    {
      ts: new Date().toLocaleTimeString(),
      speaker: "system",
      text: "JARVIS Personal Assistant ready. Enable 'Hey Jarvis' wake word or click any quick desktop action.",
    },
  ]);

  const recogRef = useRef<SpeechRecog | null>(null);
  const wakeActiveRef = useRef(false);

  const pushLog = (speaker: LogEntry["speaker"], text: string, intent?: string) => {
    setLogs((prev) => [{ ts: new Date().toLocaleTimeString(), speaker, text, intent }, ...prev.slice(0, 40)]);
  };

  useEffect(() => {
    apiFetch<{ emergency: { emergency_active: boolean; mic_muted: boolean }; desktop_bridge: { connected: boolean; message?: string; mode?: string } }>("/api/jarvis/status")
      .then((res) => {
        setEmergencyActive(res.emergency.emergency_active);
        setMicMuted(res.emergency.mic_muted);
        onEmergencyChanged(res.emergency.emergency_active);
        setBridgeInfo(
          res.desktop_bridge.connected
            ? "Electron Desktop Bridge Connected"
            : "Local Windows Allowlist Active (start desktop/ companion for global wake-word & tray)"
        );
      })
      .catch(() => setBridgeInfo("Backend status unavailable"));
  }, [onEmergencyChanged]);

  useEffect(() => {
    return () => {
      wakeActiveRef.current = false;
      recogRef.current?.stop();
      if (typeof window !== "undefined") window.speechSynthesis?.cancel();
    };
  }, []);

  function speakText(text: string) {
    if (!text || typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = language === "hi" ? "hi-IN" : "en-IN";
    utter.rate = voiceSpeed || 1.0;
    utter.volume = voiceVolume ?? 1.0;
    const voices = window.speechSynthesis.getVoices();
    const preferred = voices.find((v) =>
      /david|mark|george|rishi|prabhat|male/i.test(v.name)
    );
    if (preferred) utter.voice = preferred;
    utter.onstart = () => setSpeaking(true);
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utter);
  }

  function stopSpeaking() {
    if (typeof window !== "undefined") window.speechSynthesis?.cancel();
    setSpeaking(false);
  }

  async function runCommand(cmdText: string) {
    const clean = cmdText.trim();
    if (!clean) return;
    setCommand("");
    pushLog("user", clean);
    setBusy(true);
    try {
      const res = await apiFetch<{
        ok: boolean;
        intent: string;
        speech: string;
        screenshot_preview?: string;
      }>("/api/jarvis/command", {
        method: "POST",
        body: JSON.stringify({ command: clean, language }),
      });
      if (res.intent === "emergency_stop") {
        setEmergencyActive(true);
        onEmergencyChanged(true);
        setWakeEnabled(false);
        wakeActiveRef.current = false;
        recogRef.current?.stop();
      }
      if (res.screenshot_preview) setScreenshot(res.screenshot_preview);
      pushLog("jarvis", res.speech || "Command completed.", res.intent);
      if (res.speech) speakText(res.speech);
    } catch (err) {
      pushLog("system", err instanceof Error ? err.message : "Command failed.");
    } finally {
      setBusy(false);
    }
  }

  async function runQuickAction(action: string, params: Record<string, unknown>, label: string) {
    pushLog("user", label);
    try {
      const res = await apiFetch<{ ok: boolean; message?: string; image_base64?: string }>("/api/jarvis/action", {
        method: "POST",
        body: JSON.stringify({ action, params }),
      });
      if (res.image_base64) setScreenshot(`data:image/png;base64,${res.image_base64}`);
      const msg = res.message || (res.ok ? "Done." : "Action failed.");
      pushLog("jarvis", msg, action);
      speakText(msg);
    } catch (err) {
      pushLog("system", err instanceof Error ? err.message : "Desktop action failed.");
    }
  }

  function toggleWakeWord() {
    if (micMuted) {
      pushLog("system", "Microphone is muted. Unmute mic privacy toggle first.");
      return;
    }
    if (wakeEnabled) {
      wakeActiveRef.current = false;
      setWakeEnabled(false);
      setListening(false);
      recogRef.current?.stop();
      apiFetch("/api/jarvis/mic", { method: "POST", body: JSON.stringify({ wake_word_enabled: false, listening: false }) }).catch(() => {});
      return;
    }
    const w = window as unknown as {
      SpeechRecognition?: new () => SpeechRecog;
      webkitSpeechRecognition?: new () => SpeechRecog;
    };
    const Recog = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!Recog) {
      pushLog("system", "Continuous wake-word requires Chrome/Edge Web Speech API or the Python openWakeWord companion.");
      return;
    }
    const r = new Recog();
    r.lang = language === "hi" ? "hi-IN" : "en-IN";
    r.continuous = true;
    r.interimResults = false;
    r.onresult = (e) => {
      const last = e.results[e.results.length - 1];
      if (!last?.isFinal) return;
      const transcript = last[0]?.transcript?.trim() || "";
      if (!transcript) return;
      const lower = transcript.toLowerCase();
      if (lower.includes("stop jarvis")) {
        runCommand("stop jarvis");
        return;
      }
      if (lower.includes("hey jarvis") || lower.includes("ok jarvis")) {
        const after = transcript.replace(/.*?(hey|ok)\s+jarvis[,:\s]*/i, "").trim();
        if (after) runCommand(after);
        else {
          pushLog("jarvis", "Yes? I'm listening.", "wake");
          speakText("Yes, I am listening.");
        }
      }
    };
    r.onend = () => {
      if (wakeActiveRef.current) {
        try { r.start(); } catch { setListening(false); }
      } else {
        setListening(false);
      }
    };
    r.onerror = () => setListening(false);
    recogRef.current = r;
    wakeActiveRef.current = true;
    setWakeEnabled(true);
    setListening(true);
    r.start();
    apiFetch("/api/jarvis/mic", { method: "POST", body: JSON.stringify({ wake_word_enabled: true, listening: true }) }).catch(() => {});
    pushLog("system", "Wake-word listener active — say 'Hey Jarvis, open VS Code' or 'Stop Jarvis'.");
  }

  async function toggleMicMute() {
    const next = !micMuted;
    setMicMuted(next);
    if (next) {
      wakeActiveRef.current = false;
      setWakeEnabled(false);
      setListening(false);
      recogRef.current?.stop();
    }
    await apiFetch("/api/jarvis/mic", { method: "POST", body: JSON.stringify({ mic_muted: next }) }).catch(() => {});
  }

  async function triggerStop() {
    stopSpeaking();
    wakeActiveRef.current = false;
    setWakeEnabled(false);
    setListening(false);
    recogRef.current?.stop();
    await apiFetch("/api/jarvis/stop", { method: "POST" }).catch(() => {});
    setEmergencyActive(true);
    onEmergencyChanged(true);
    pushLog("system", "EMERGENCY STOP triggered — all voice loops and managed processes halted.");
  }

  async function resetStop() {
    await apiFetch("/api/jarvis/reset", { method: "POST" }).catch(() => {});
    setEmergencyActive(false);
    onEmergencyChanged(false);
    pushLog("system", "Emergency stop cleared. JARVIS systems armed.");
  }

  const avatarState = emergencyActive ? "stopped" : speaking ? "speaking" : listening ? "listening" : busy ? "thinking" : "idle";

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-6">
      <div className="glass-panel glass-glow rounded-3xl p-6 flex flex-col lg:flex-row items-center gap-8">
        <div className="flex flex-col items-center space-y-4 shrink-0">
          <JarvisAvatar size="xl" state={avatarState} />
          <div className="text-xs uppercase tracking-[0.22em] font-semibold text-cyan-300">
            {emergencyActive ? "STOPPED" : speaking ? "SPEAKING" : listening ? "LISTENING ('HEY JARVIS')" : busy ? "PROCESSING" : "STANDBY"}
          </div>
        </div>

        <div className="flex-1 space-y-4 w-full">
          <div>
            <h1 className="text-2xl font-extrabold text-gradient">Personal JARVIS Mode</h1>
            <p className="text-xs text-[var(--text-secondary)] mt-1">{bridgeInfo}</p>
          </div>

          <div className="flex flex-wrap gap-2.5">
            <button
              onClick={toggleWakeWord}
              className={`px-4 py-2 rounded-xl text-xs font-semibold flex items-center gap-2 border transition ${
                wakeEnabled
                  ? "bg-emerald-500/20 border-emerald-400/50 text-emerald-200"
                  : "btn-primary"
              }`}
            >
              {wakeEnabled ? <Mic className="w-4 h-4 animate-pulse" /> : <Play className="w-4 h-4" />}
              {wakeEnabled ? "Wake Word Active" : "Enable 'Hey Jarvis'"}
            </button>

            <button
              onClick={toggleMicMute}
              className={`px-3.5 py-2 rounded-xl text-xs border flex items-center gap-1.5 transition ${
                micMuted ? "bg-amber-500/20 border-amber-400/40 text-amber-200" : "border-[var(--border-subtle)] hover:bg-white/5"
              }`}
            >
              {micMuted ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
              {micMuted ? "Mic Muted (Private)" : "Mic Privacy: On"}
            </button>

            {speaking && (
              <button
                onClick={stopSpeaking}
                className="px-3.5 py-2 rounded-xl text-xs border border-blue-400/40 bg-blue-500/15 flex items-center gap-1.5"
              >
                <VolumeX className="w-4 h-4" /> Interrupt Speech
              </button>
            )}

            {emergencyActive ? (
              <button
                onClick={resetStop}
                className="px-3.5 py-2 rounded-xl text-xs border border-emerald-400/50 bg-emerald-500/20 text-emerald-200 flex items-center gap-1.5"
              >
                <RotateCcw className="w-4 h-4" /> Reset Emergency Stop
              </button>
            ) : (
              <button
                onClick={triggerStop}
                className="px-3.5 py-2 rounded-xl text-xs border border-rose-500/50 bg-rose-500/20 text-rose-200 hover:bg-rose-500/30 flex items-center gap-1.5"
              >
                <ShieldAlert className="w-4 h-4" /> Stop Jarvis
              </button>
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              runCommand(command);
            }}
            className="flex gap-2"
          >
            <input
              value={command}
              onChange={(e) => setCommand(e.target.value)}
              placeholder='Try: "Hey Jarvis, open VS Code" or "Open my coding environment" or "Create a folder named Demo on desktop"'
              className="input-jarvis flex-1 rounded-xl px-4 py-2.5 text-sm"
            />
            <button type="submit" disabled={busy || !command.trim()} className="btn-primary px-4 rounded-xl flex items-center gap-1.5 text-sm">
              <Send className="w-4 h-4" /> Run
            </button>
          </form>
        </div>
      </div>

      {/* Windows Control Panel */}
      <div>
        <h2 className="text-xs font-bold uppercase tracking-wider text-cyan-300 mb-3">Allowlisted Windows Desktop Actions</h2>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { label: "Open Coding Env", icon: Code2, fn: () => runQuickAction("open_coding_environment", {}, "Open coding environment") },
            { label: "Open Chrome", icon: Chrome, fn: () => runQuickAction("open_app", { app: "chrome" }, "Open Chrome") },
            { label: "Open VS Code", icon: Code2, fn: () => runQuickAction("open_app", { app: "vscode" }, "Open VS Code") },
            { label: "Open Downloads", icon: FolderOpen, fn: () => runQuickAction("open_folder", { folder: "downloads" }, "Open Downloads folder") },
            { label: "Create Desktop Folder", icon: FolderPlus, fn: () => runQuickAction("create_folder", { name: "JARVIS_Workspace", location: "desktop" }, "Create JARVIS_Workspace on Desktop") },
            { label: "Open Terminal", icon: Terminal, fn: () => runQuickAction("open_app", { app: "terminal" }, "Open Terminal") },
            { label: "Explain My Screen", icon: Camera, fn: () => runCommand("Explain the code on my screen") },
            { label: "System Status", icon: Cpu, fn: () => runCommand("System status") },
          ].map((btn) => {
            const Icon = btn.icon;
            return (
              <button
                key={btn.label}
                onClick={btn.fn}
                className="glass-panel hover:border-cyan-400/50 rounded-2xl p-3.5 flex items-center gap-3 text-left text-xs font-medium transition"
              >
                <Icon className="w-4 h-4 text-cyan-300 shrink-0" />
                <span>{btn.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 glass-panel rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">Command Execution Log</h3>
            <Volume2 className="w-4 h-4 text-[var(--text-muted)]" />
          </div>
          <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
            {logs.map((l, i) => (
              <div
                key={i}
                className={`rounded-xl p-2.5 text-xs border ${
                  l.speaker === "user"
                    ? "bg-blue-500/10 border-blue-400/25"
                    : l.speaker === "jarvis"
                    ? "bg-cyan-500/10 border-cyan-400/25"
                    : "bg-white/5 border-[var(--border-subtle)] text-[var(--text-secondary)]"
                }`}
              >
                <div className="flex items-center justify-between text-[10px] text-[var(--text-muted)] mb-0.5">
                  <span className="uppercase font-semibold">{l.speaker} {l.intent ? `• ${l.intent}` : ""}</span>
                  <span>{l.ts}</span>
                </div>
                <p className="whitespace-pre-wrap">{l.text}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="glass-panel rounded-2xl p-4 space-y-3">
          <h3 className="text-xs font-bold uppercase tracking-wider text-cyan-300">Screen Capture Preview</h3>
          {screenshot ? (
            <img src={screenshot} alt="Captured screen" className="w-full rounded-xl border border-cyan-400/30" />
          ) : (
            <div className="h-48 rounded-xl border border-dashed border-[var(--border-subtle)] flex flex-col items-center justify-center text-xs text-[var(--text-muted)] gap-2">
              <Camera className="w-6 h-6 text-cyan-400/50" />
              <span>Click &quot;Explain My Screen&quot; to capture a snapshot.</span>
            </div>
          )}
          <div className="text-[11px] text-[var(--text-muted)] flex items-center gap-1.5">
            <Square className="w-3 h-3 text-emerald-400" />
            Say &quot;Stop Jarvis&quot; anytime to halt automation.
          </div>
        </div>
      </div>
    </div>
  );
}

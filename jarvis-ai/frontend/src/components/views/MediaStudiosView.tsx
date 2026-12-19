"use client";

import React, { useEffect, useState } from "react";
import { AlertCircle, Image as ImageIcon, Loader2, Mic, Upload, Video, Volume2 } from "lucide-react";
import { apiFetch } from "@/services/api";
import type { NavView } from "@/lib/types";

interface StudioAsset {
  id: string;
  media_type: string;
  prompt: string;
  provider: string;
  remote_url: string;
  analysis: string;
}

export function ImageStudioView({ onNavigate }: { onNavigate: (v: NavView) => void }) {
  const [prompt, setPrompt] = useState("");
  const [size, setSize] = useState("1024x1024");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [visionFile, setVisionFile] = useState<File | null>(null);
  const [visionQ, setVisionQ] = useState("Describe this image in detail.");
  const [visionOut, setVisionOut] = useState("");
  const [assets, setAssets] = useState<StudioAsset[]>([]);

  useEffect(() => {
    apiFetch<{ assets: StudioAsset[] }>("/api/studio/assets?media_type=image")
      .then((r) => setAssets(r.assets))
      .catch(() => {});
  }, []);

  async function generate(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim()) return;
    setBusy(true);
    setNotice("");
    try {
      const res = await apiFetch<{ ok: boolean; configured: boolean; message?: string; assets?: { id: string; url: string; prompt: string; provider: string }[] }>(
        "/api/studio/image/generate",
        { method: "POST", body: JSON.stringify({ prompt, size }) }
      );
      if (!res.configured) {
        setNotice(res.message || "Configure an image provider in Settings.");
      } else if (res.assets?.length) {
        setAssets((prev) => [
          ...res.assets!.map((a) => ({ id: a.id, media_type: "image", prompt: a.prompt, provider: a.provider, remote_url: a.url, analysis: "" })),
          ...prev,
        ]);
      }
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Image generation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function analyzeImage() {
    if (!visionFile) return;
    setBusy(true);
    setVisionOut("");
    try {
      const fd = new FormData();
      fd.append("file", visionFile);
      fd.append("question", visionQ);
      const res = await apiFetch<{ ok: boolean; analysis?: string; message?: string }>("/api/studio/image/analyze", {
        method: "POST",
        body: fd,
      });
      setVisionOut(res.analysis || res.message || "No analysis returned.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-6">
      <div className="glass-panel glass-glow rounded-3xl p-6 space-y-4">
        <div className="flex items-center gap-3">
          <ImageIcon className="w-6 h-6 text-cyan-300" />
          <div>
            <h1 className="text-2xl font-extrabold text-gradient">AI Image Studio</h1>
            <p className="text-xs text-[var(--text-secondary)]">Real DALL·E 3 (OpenAI) or FLUX Schnell (Replicate) generation + Gemini/OpenAI Vision analysis.</p>
          </div>
        </div>
        <form onSubmit={generate} className="flex flex-col sm:flex-row gap-2.5">
          <input value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Describe the image to generate..." className="input-jarvis flex-1 rounded-xl px-4 py-2.5 text-sm" />
          <select value={size} onChange={(e) => setSize(e.target.value)} className="input-jarvis rounded-xl px-3 py-2.5 text-xs">
            <option value="1024x1024">1024×1024</option>
            <option value="1792x1024">1792×1024</option>
            <option value="1024x1792">1024×1792</option>
          </select>
          <button disabled={busy || !prompt.trim()} className="btn-primary px-5 py-2.5 rounded-xl text-xs flex items-center gap-1.5">
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <ImageIcon className="w-4 h-4" />} Generate
          </button>
        </form>
        {notice && (
          <div className="rounded-xl border border-amber-400/35 bg-amber-500/10 p-3 text-xs text-amber-200 flex items-center justify-between gap-3">
            <span className="flex items-center gap-2"><AlertCircle className="w-4 h-4 shrink-0" /> {notice}</span>
            <button onClick={() => onNavigate("settings")} className="underline shrink-0">Open Settings</button>
          </div>
        )}
      </div>

      <div className="glass-panel rounded-2xl p-5 space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-cyan-300">Image Understanding (Vision)</h2>
        <div className="flex flex-col sm:flex-row gap-2.5 items-center">
          <label className="px-3.5 py-2 rounded-xl border border-cyan-400/35 text-xs cursor-pointer flex items-center gap-1.5">
            <Upload className="w-3.5 h-3.5" /> {visionFile ? visionFile.name : "Upload Image"}
            <input type="file" accept="image/*" className="hidden" onChange={(e) => setVisionFile(e.target.files?.[0] || null)} />
          </label>
          <input value={visionQ} onChange={(e) => setVisionQ(e.target.value)} className="input-jarvis flex-1 rounded-xl px-3 py-2 text-xs" />
          <button onClick={analyzeImage} disabled={!visionFile || busy} className="btn-primary px-4 py-2 rounded-xl text-xs">Analyze</button>
        </div>
        {visionOut && <div className="text-xs bg-black/30 rounded-xl p-3 border border-[var(--border-subtle)] whitespace-pre-wrap">{visionOut}</div>}
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {assets.map((a) => (
          <div key={a.id} className="glass-panel rounded-2xl overflow-hidden">
            {a.remote_url && <img src={a.remote_url} alt={a.prompt} className="w-full h-52 object-cover" />}
            <div className="p-3 text-xs space-y-1">
              <div className="font-medium line-clamp-2">{a.prompt}</div>
              <div className="text-[10px] text-[var(--text-muted)]">{a.provider}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

export function VideoStudioView({ onNavigate }: { onNavigate: (v: NavView) => void }) {
  const [prompt, setPrompt] = useState("");
  const [notice, setNotice] = useState("");
  const [uploadRes, setUploadRes] = useState("");

  async function generateVideo(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch<{ configured: boolean; message: string }>("/api/studio/video/generate", {
      method: "POST",
      body: JSON.stringify({ prompt, duration_seconds: 5 }),
    });
    setNotice(res.message);
  }

  async function uploadVideo(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    const res = await apiFetch<{ asset: { analysis: string } }>("/api/studio/video/upload", { method: "POST", body: fd });
    setUploadRes(res.asset.analysis);
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-6">
      <div className="glass-panel glass-glow rounded-3xl p-6 space-y-4">
        <div className="flex items-center gap-3">
          <Video className="w-6 h-6 text-cyan-300" />
          <div>
            <h1 className="text-2xl font-extrabold text-gradient">AI Video Studio</h1>
            <p className="text-xs text-[var(--text-secondary)]">Video upload analysis & configurable Runway generation API (no simulated outputs).</p>
          </div>
        </div>
        <form onSubmit={generateVideo} className="flex gap-2.5">
          <input value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="Describe video scene to generate via Runway..." className="input-jarvis flex-1 rounded-xl px-4 py-2.5 text-sm" />
          <button disabled={!prompt.trim()} className="btn-primary px-5 py-2.5 rounded-xl text-xs">Generate Video</button>
        </form>
        {notice && (
          <div className="rounded-xl border border-amber-400/35 bg-amber-500/10 p-3 text-xs text-amber-200 flex items-center justify-between gap-2">
            <span>{notice}</span>
            <button onClick={() => onNavigate("settings")} className="underline">Configure Runway</button>
          </div>
        )}
      </div>

      <div className="glass-panel rounded-2xl p-6 space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-cyan-300">Video Upload & Understanding</h2>
        <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-dashed border-cyan-400/40 text-xs text-cyan-200 cursor-pointer hover:bg-cyan-500/10">
          <Upload className="w-4 h-4" /> Upload MP4 / WebM / MOV
          <input type="file" accept="video/*" className="hidden" onChange={(e) => e.target.files?.[0] && uploadVideo(e.target.files[0])} />
        </label>
        {uploadRes && <p className="text-xs text-[var(--text-secondary)] bg-black/25 rounded-xl p-3 border border-[var(--border-subtle)]">{uploadRes}</p>}
      </div>
    </div>
  );
}

export function VoiceAssistantView({
  language,
  onLanguageChange,
  voiceSpeed,
  voiceVolume,
  onVoiceSettingsChange,
}: {
  language: "en" | "hi" | "hinglish";
  onLanguageChange: (l: "en" | "hi" | "hinglish") => void;
  voiceSpeed: number;
  voiceVolume: number;
  onVoiceSettingsChange: (speed: number, volume: number) => void;
}) {
  const [caps, setCaps] = useState<{
    wake_word_phrase: string;
    stt_providers: Record<string, { available: boolean; label: string }>;
    tts_providers: Record<string, { available: boolean; label: string }>;
    wake_word_engines: Record<string, { available: boolean; label?: string; install_hint?: string }>;
    ffmpeg_installed: boolean;
  } | null>(null);
  const [testPhrase, setTestPhrase] = useState("Hello! I am JARVIS, your personal AI assistant. Aap kaise madad chaahte hain?");

  useEffect(() => {
    apiFetch<typeof caps>("/api/jarvis/voice/capabilities").then(setCaps).catch(() => {});
  }, []);

  function testSpeak() {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(testPhrase);
    u.lang = language === "hi" ? "hi-IN" : "en-IN";
    u.rate = voiceSpeed;
    u.volume = voiceVolume;
    window.speechSynthesis.speak(u);
  }

  return (
    <div className="flex-1 overflow-y-auto p-6 space-y-6">
      <div className="glass-panel glass-glow rounded-3xl p-6 space-y-4">
        <div className="flex items-center gap-3">
          <Mic className="w-6 h-6 text-cyan-300" />
          <div>
            <h1 className="text-2xl font-extrabold text-gradient">Voice Assistant & Multilingual Speech</h1>
            <p className="text-xs text-[var(--text-secondary)]">English, Hindi & Hinglish recognition and natural voice playback configuration.</p>
          </div>
        </div>

        <div className="grid sm:grid-cols-3 gap-4">
          <div>
            <label className="text-xs text-[var(--text-secondary)] block mb-1">Language Mode</label>
            <select value={language} onChange={(e) => onLanguageChange(e.target.value as "en" | "hi" | "hinglish")} className="input-jarvis w-full rounded-xl px-3 py-2 text-xs">
              <option value="en">English (en-IN / en-US)</option>
              <option value="hi">Hindi (हिंदी - hi-IN)</option>
              <option value="hinglish">Hinglish (Auto Mix)</option>
            </select>
          </div>
          <div>
            <label className="text-xs text-[var(--text-secondary)] block mb-1">Voice Speed ({voiceSpeed.toFixed(1)}×)</label>
            <input type="range" min="0.6" max="1.6" step="0.1" value={voiceSpeed} onChange={(e) => onVoiceSettingsChange(parseFloat(e.target.value), voiceVolume)} className="w-full accent-cyan-400" />
          </div>
          <div>
            <label className="text-xs text-[var(--text-secondary)] block mb-1">Volume ({Math.round(voiceVolume * 100)}%)</label>
            <input type="range" min="0" max="1" step="0.05" value={voiceVolume} onChange={(e) => onVoiceSettingsChange(voiceSpeed, parseFloat(e.target.value))} className="w-full accent-cyan-400" />
          </div>
        </div>

        <div className="flex gap-2">
          <input value={testPhrase} onChange={(e) => setTestPhrase(e.target.value)} className="input-jarvis flex-1 rounded-xl px-3 py-2 text-xs" />
          <button onClick={testSpeak} className="btn-primary px-4 py-2 rounded-xl text-xs flex items-center gap-1.5">
            <Volume2 className="w-4 h-4" /> Test Voice
          </button>
        </div>
      </div>

      {caps && (
        <div className="grid md:grid-cols-3 gap-4">
          <div className="glass-panel rounded-2xl p-4 space-y-2">
            <h3 className="text-xs font-bold uppercase text-cyan-300">Speech-to-Text</h3>
            {Object.entries(caps.stt_providers).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between text-xs py-1">
                <span>{v.label}</span>
                <span className={v.available ? "text-emerald-300" : "text-[var(--text-muted)]"}>{v.available ? "Ready" : "Setup"}</span>
              </div>
            ))}
          </div>
          <div className="glass-panel rounded-2xl p-4 space-y-2">
            <h3 className="text-xs font-bold uppercase text-cyan-300">Text-to-Speech</h3>
            {Object.entries(caps.tts_providers).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between text-xs py-1">
                <span>{v.label}</span>
                <span className={v.available ? "text-emerald-300" : "text-[var(--text-muted)]"}>{v.available ? "Ready" : "Setup"}</span>
              </div>
            ))}
          </div>
          <div className="glass-panel rounded-2xl p-4 space-y-2">
            <h3 className="text-xs font-bold uppercase text-cyan-300">Wake Word (&quot;{caps.wake_word_phrase}&quot;)</h3>
            {Object.entries(caps.wake_word_engines).map(([k, v]) => (
              <div key={k} className="text-xs py-1 space-y-0.5">
                <div className="flex justify-between">
                  <span>{v.label || k}</span>
                  <span className={v.available ? "text-emerald-300" : "text-[var(--text-muted)]"}>{v.available ? "Ready" : "Optional"}</span>
                </div>
                {!v.available && v.install_hint && <code className="text-[10px] text-cyan-300/80 block">{v.install_hint}</code>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

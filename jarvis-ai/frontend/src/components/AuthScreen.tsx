"use client";

import React, { useEffect, useState } from "react";
import { Lock, Mail, User as UserIcon, ArrowRight, ShieldCheck } from "lucide-react";
import { JarvisAvatar } from "@/components/JarvisAvatar";
import { apiFetch, setStoredToken } from "@/services/api";
import type { UserProfile } from "@/lib/types";

interface AuthScreenProps {
  onAuthenticated: (user: UserProfile) => void;
}

export function AuthScreen({ onAuthenticated }: AuthScreenProps) {
  const [mode, setMode] = useState<"login" | "register">("register");
  const [hasUsers, setHasUsers] = useState<boolean | null>(null);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [language, setLanguage] = useState<"en" | "hi" | "hinglish">("en");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<{ has_users: boolean }>("/api/auth/setup-status")
      .then((res) => {
        setHasUsers(res.has_users);
        setMode(res.has_users ? "login" : "register");
      })
      .catch(() => {
        setError("Cannot reach JARVIS backend at http://127.0.0.1:8000. Start the backend server and reload.");
      });
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const endpoint = mode === "register" ? "/api/auth/register" : "/api/auth/login";
      const payload =
        mode === "register"
          ? { name: name || "Operator", email, password, preferred_language: language }
          : { email, password };
      const res = await apiFetch<{ token: string; user: UserProfile }>(endpoint, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setStoredToken(res.token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <div className="glass-panel glass-glow w-full max-w-md rounded-3xl p-8 space-y-6">
        <div className="flex flex-col items-center text-center space-y-3">
          <JarvisAvatar size="lg" state="idle" />
          <h1 className="text-3xl font-extrabold tracking-wide text-gradient">JARVIS AI</h1>
          <p className="text-sm text-[var(--text-secondary)]">
            {hasUsers === false
              ? "First-time setup — create your encrypted local workspace account."
              : "Personal AI Assistant & Windows Desktop Command Center"}
          </p>
        </div>

        <div className="grid grid-cols-2 rounded-xl bg-black/30 p-1 border border-[var(--border-subtle)]">
          <button
            type="button"
            onClick={() => setMode("login")}
            className={`py-2 text-sm rounded-lg transition font-medium ${
              mode === "login" ? "bg-cyan-500/20 text-cyan-300 border border-cyan-400/30" : "text-[var(--text-secondary)]"
            }`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => setMode("register")}
            className={`py-2 text-sm rounded-lg transition font-medium ${
              mode === "register" ? "bg-cyan-500/20 text-cyan-300 border border-cyan-400/30" : "text-[var(--text-secondary)]"
            }`}
          >
            Create Account
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="text-xs text-[var(--text-secondary)] mb-1 block">Full Name</label>
              <div className="relative">
                <UserIcon className="w-4 h-4 text-cyan-400 absolute left-3 top-3" />
                <input
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Mohit"
                  className="input-jarvis w-full rounded-xl pl-10 pr-3 py-2.5 text-sm"
                />
              </div>
            </div>
          )}

          <div>
            <label className="text-xs text-[var(--text-secondary)] mb-1 block">Email</label>
            <div className="relative">
              <Mail className="w-4 h-4 text-cyan-400 absolute left-3 top-3" />
              <input
                required
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="input-jarvis w-full rounded-xl pl-10 pr-3 py-2.5 text-sm"
              />
            </div>
          </div>

          <div>
            <label className="text-xs text-[var(--text-secondary)] mb-1 block">Password</label>
            <div className="relative">
              <Lock className="w-4 h-4 text-cyan-400 absolute left-3 top-3" />
              <input
                required
                minLength={6}
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                className="input-jarvis w-full rounded-xl pl-10 pr-3 py-2.5 text-sm"
              />
            </div>
          </div>

          {mode === "register" && (
            <div>
              <label className="text-xs text-[var(--text-secondary)] mb-1 block">Preferred Assistant Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value as "en" | "hi" | "hinglish")}
                className="input-jarvis w-full rounded-xl px-3 py-2.5 text-sm"
              >
                <option value="en">English</option>
                <option value="hi">Hindi (हिंदी)</option>
                <option value="hinglish">Hinglish (Mix)</option>
              </select>
            </div>
          )}

          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="btn-primary w-full py-2.5 rounded-xl flex items-center justify-center gap-2 text-sm"
          >
            <span>{loading ? "Authenticating..." : mode === "register" ? "Initialize JARVIS" : "Unlock Workspace"}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </form>

        <div className="flex items-center justify-center gap-2 text-[11px] text-[var(--text-muted)]">
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
          <span>Argon2 password hashing • Fernet-encrypted API key vault</span>
        </div>
      </div>
    </div>
  );
}

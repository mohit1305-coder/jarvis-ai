"use client";

import React from "react";

interface JarvisAvatarProps {
  size?: "sm" | "md" | "lg" | "xl";
  state?: "idle" | "listening" | "thinking" | "speaking" | "stopped";
  className?: string;
}

export function JarvisAvatar({
  size = "md",
  state = "idle",
  className = "",
}: JarvisAvatarProps) {
  const dims =
    size === "sm"
      ? "h-9 w-9"
      : size === "md"
      ? "h-16 w-16"
      : size === "lg"
      ? "h-28 w-28"
      : "h-44 w-44";

  const coreColor =
    state === "stopped"
      ? "from-rose-500 via-red-400 to-rose-700"
      : state === "listening"
      ? "from-emerald-300 via-cyan-400 to-blue-600"
      : state === "thinking"
      ? "from-blue-300 via-indigo-400 to-cyan-400"
      : "from-cyan-200 via-cyan-400 to-blue-600";

  const ringBorder =
    state === "stopped"
      ? "border-rose-400/60"
      : state === "listening"
      ? "border-emerald-400/70"
      : "border-cyan-400/50";

  return (
    <div
      className={`relative flex items-center justify-center ${dims} ${className}`}
      aria-label={`JARVIS avatar ${state}`}
    >
      {/* Ambient glow */}
      <div
        className={`absolute inset-0 rounded-full blur-xl opacity-60 pulse-ring ${
          state === "stopped"
            ? "bg-rose-500/40"
            : state === "listening"
            ? "bg-emerald-400/45"
            : "bg-cyan-400/40"
        }`}
      />
      {/* Outer rotating dashed ring */}
      <div
        className={`absolute inset-0 rounded-full border-2 border-dashed ${ringBorder} orbit-slow`}
      />
      {/* Middle counter-rotating ring */}
      <div
        className={`absolute inset-[14%] rounded-full border ${
          state === "stopped" ? "border-rose-300/70" : "border-blue-400/65"
        } border-t-transparent orbit-med`}
      />
      {/* Inner reactor ring */}
      <div
        className={`absolute inset-[27%] rounded-full border ${
          state === "stopped" ? "border-rose-200/80" : "border-cyan-300/80"
        } ${state === "listening" || state === "speaking" ? "animate-ping" : ""}`}
        style={{ animationDuration: "2.2s" }}
      />
      {/* Glowing core */}
      <div
        className={`relative h-[44%] w-[44%] rounded-full bg-gradient-to-br ${coreColor} shadow-[0_0_28px_rgba(34,211,238,0.85)] flex items-center justify-center`}
      >
        <div className="h-[42%] w-[42%] rounded-full bg-white/90 shadow-[0_0_12px_#ffffff]" />
      </div>
    </div>
  );
}

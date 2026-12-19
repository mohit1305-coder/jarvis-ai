import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "JARVIS AI — Personal AI Assistant & Desktop Command Center",
  description:
    "Next-generation All-in-One AI Assistant with Personal JARVIS voice control, multi-provider LLM routing, RAG, Deep Research, and AI Software Developer.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark">
      <body>{children}</body>
    </html>
  );
}

import React, { useState } from 'react';

export default function App() {
  const [count, setCount] = useState(0);
  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-950 via-blue-950/30 to-slate-950 text-slate-100 p-8">
      <div className="max-w-5xl mx-auto space-y-12">
        <header className="flex items-center justify-between">
          <span className="text-xl font-bold tracking-wider text-cyan-400">Jarvais</span>
          <button
            onClick={() => setCount((c) => c + 1)}
            className="px-4 py-2 rounded-full bg-cyan-500/20 border border-cyan-400/40 hover:bg-cyan-500/30 transition"
          >
            Interactive Clicks: {count}
          </button>
        </header>
        <main className="text-center py-16 space-y-6">
          <h1 className="text-5xl font-extrabold bg-gradient-to-r from-white via-cyan-200 to-blue-400 bg-clip-text text-transparent">
            Jarvais
          </h1>
          <p className="text-slate-400 text-lg max-w-2xl mx-auto">
            Scaffolded by JARVIS AI Software Developer using React + Vite + Tailwind CSS.
          </p>
        </main>
        <section className="grid md:grid-cols-3 gap-6">
          {['Architecture Ready', 'Tailwind Styled', 'JARVIS Editable'].map((feat) => (
            <div key={feat} className="rounded-2xl border border-cyan-500/20 bg-slate-900/60 p-6 backdrop-blur">
              <h3 className="text-cyan-300 font-semibold text-lg mb-2">{feat}</h3>
              <p className="text-slate-400 text-sm">Ask JARVIS to extend components, add routes, connect APIs, or debug errors.</p>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}

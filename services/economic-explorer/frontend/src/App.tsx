import React from "react";

export default function App() {
  return (
    <main className="min-h-screen bg-zinc-950 text-zinc-100 p-8 font-sans">
      <header className="max-w-6xl mx-auto border-b border-zinc-800 pb-4 mb-8">
        <h1 className="text-2xl font-semibold tracking-tight">ABM + SFC Economic Explorer</h1>
        <p className="text-sm text-zinc-400 mt-1">
          MonteCarloChart · PolicyImpactPanel · SFCBalanceView (DuckDB OLAP + FastAPI)
        </p>
      </header>
      <section className="max-w-6xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="rounded border border-zinc-800 bg-zinc-900/60 p-5">
          <h2 className="font-medium text-zinc-200">MonteCarloChart</h2>
          <p className="text-xs text-zinc-400 mt-2">Quantis P10, P50 e P90 via /api/v1/monte-carlo.</p>
        </div>
        <div className="rounded border border-zinc-800 bg-zinc-900/60 p-5">
          <h2 className="font-medium text-zinc-200">PolicyImpactPanel</h2>
          <p className="text-xs text-zinc-400 mt-2">Efeitos Diretos, Indiretos e Induzidos via /api/v1/impact-analysis.</p>
        </div>
        <div className="rounded border border-zinc-800 bg-zinc-900/60 p-5">
          <h2 className="font-medium text-zinc-200">SFCBalanceView</h2>
          <p className="text-xs text-zinc-400 mt-2">Auditoria de fechamento contábil via /api/v1/sfc-audit.</p>
        </div>
      </section>
    </main>
  );
}

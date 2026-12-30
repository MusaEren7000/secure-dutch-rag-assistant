"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/context/AuthContext";
import { ApiError, DEMO_PERSONAS, type DemoPersona } from "@/lib/api";

export default function LoginPage() {
  const router = useRouter();
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showManual, setShowManual] = useState(false);

  async function doLogin(userValue: string, passValue: string, label: string) {
    setError(null);
    setSubmitting(label);
    try {
      await login(userValue, passValue);
      router.push("/chat");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Inloggen mislukt.");
    } finally {
      setSubmitting(null);
    }
  }

  function handleFormSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void doLogin(username, password, "form");
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-6 py-12">
      <div className="w-full max-w-sm space-y-6">
        <div className="flex flex-col items-center text-center">
          <span className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-navy-800 text-sm font-semibold tracking-tight text-white shadow-sm">
            VB
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950 dark:text-white">
            Kies een demo-rol
          </h1>
          <p className="mt-1.5 text-sm text-slate-500 dark:text-neutral-400">
            Van der Berg &amp; De Vries Accountants B.V.
          </p>
        </div>

        {error && (
          <p role="alert" className="text-center text-xs text-rose-600 dark:text-rose-400">
            {error}
          </p>
        )}

        <div className="divide-y divide-slate-200 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:divide-white/[0.07] dark:border-white/[0.09] dark:bg-[#13161c]">
          {DEMO_PERSONAS.map((persona: DemoPersona) => (
            <button
              key={persona.username}
              type="button"
              disabled={submitting !== null}
              onClick={() => void doLogin(persona.username, persona.password, persona.username)}
              className="flex w-full items-center justify-between gap-3 px-4 py-3.5 text-left transition-colors hover:bg-navy-50/60 disabled:opacity-50 dark:hover:bg-white/[0.04]"
            >
              <span className="flex items-center gap-3">
                <span className={`h-2 w-2 shrink-0 rounded-full ${persona.accentDotClass}`} />
                <span className="leading-tight">
                  <span className="block text-sm font-medium text-slate-950 dark:text-white">
                    {submitting === persona.username ? "Inloggen…" : persona.personName}
                  </span>
                  <span className="block text-xs text-slate-500 dark:text-neutral-400">
                    {persona.roleLabel}
                  </span>
                </span>
              </span>
              <span className="tabular-nums text-xs text-slate-400">
                {persona.visibleCount} docs
              </span>
            </button>
          ))}
        </div>

        <div className="text-center">
          <button
            type="button"
            onClick={() => setShowManual((prev) => !prev)}
            className="text-xs text-slate-500 transition-colors hover:text-navy-800 dark:text-neutral-400 dark:hover:text-white"
          >
            {showManual ? "Verberg handmatig inloggen" : "Handmatig inloggen"}
          </button>
        </div>

        {showManual && (
          <form onSubmit={handleFormSubmit} className="space-y-3">
            <input
              type="text"
              required
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Gebruikersnaam"
              className="w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-300 focus:outline-none dark:border-white/10 dark:bg-transparent dark:text-white"
            />
            <input
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Wachtwoord"
              className="w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-navy-300 focus:outline-none dark:border-white/10 dark:bg-transparent dark:text-white"
            />
            <button
              type="submit"
              disabled={submitting !== null}
              className="w-full rounded-xl bg-navy-800 py-2.5 text-sm font-medium text-white transition-colors hover:bg-navy-700 disabled:opacity-50 dark:bg-navy-600"
            >
              {submitting === "form" ? "Bezig…" : "Inloggen"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}

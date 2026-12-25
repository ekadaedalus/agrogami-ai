"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { useState, useSyncExternalStore } from "react";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { api, ApiError } from "@/lib/api";

// sessionStorage: the code stays in this browser tab and is gone when the tab closes. It never goes into a
// web address, a cookie or a log.
const STORAGE_KEY = "agrogami_access_code";
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

function store(code: string | null) {
  if (code === null) sessionStorage.removeItem(STORAGE_KEY);
  else sessionStorage.setItem(STORAGE_KEY, code);
  listeners.forEach((listener) => listener());
}

/**
 * The access code to pass to `api()` as `token: code || undefined`.
 * `null`: not signed in. `""`: the local demo, which needs no code. `undefined`: not known yet (server render).
 */
export function useAccessCode(): string | null | undefined {
  return useSyncExternalStore(
    subscribe,
    () => sessionStorage.getItem(STORAGE_KEY),
    () => undefined,
  );
}

export function useSignOut() {
  const client = useQueryClient();
  return () => {
    store(null);
    client.clear(); // everything cached was read with this code
  };
}

/** Shows its children only after the server has accepted the access code. */
export function AccessGate({ children }: { children: React.ReactNode }) {
  const t = useTranslations("lending.access");
  const code = useAccessCode();
  const signOut = useSignOut();
  if (code === undefined) return <p className="text-muted-foreground">{t("loading")}</p>;
  if (code === null) return <SignIn />;
  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center gap-3 text-sm text-muted-foreground">
        <span>{code ? t("signedIn") : t("localDemo")}</span>
        <Button variant="outline" className="h-11 px-4" onClick={signOut}>
          {t("signOut")}
        </Button>
      </div>
      {children}
    </div>
  );
}

function SignIn() {
  const t = useTranslations("lending.access");
  const [problem, setProblem] = useState<"wrong" | "missing" | "tooMany" | "offline" | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const code = String(new FormData(event.currentTarget).get("code") ?? "").trim();
    setBusy(true);
    setProblem(null);
    try {
      await api("/api/v1/lending/desk/session", z.unknown(), { token: code || undefined });
      store(code);
    } catch (error) {
      const status = error instanceof ApiError ? error.status : 0;
      setProblem(status === 401 ? (code ? "wrong" : "missing") : status === 429 ? "tooMany" : "offline");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="max-w-md space-y-3">
      <Label htmlFor="access-code" className="text-base">
        {t("label")}
      </Label>
      <Input
        id="access-code"
        name="code"
        type="password"
        autoComplete="off"
        className="h-11"
        aria-describedby="access-help access-problem"
        aria-invalid={problem === "wrong" || problem === "missing"}
      />
      <p id="access-help" className="text-sm text-muted-foreground">
        {t("help")}
      </p>
      <p id="access-problem" role="alert" className="text-destructive empty:hidden">
        {problem && t(problem)}
      </p>
      <Button type="submit" disabled={busy} className="h-11 px-5">
        {t("signIn")}
      </Button>
    </form>
  );
}

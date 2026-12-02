"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { ChevronDown, ChevronUp, RefreshCw, Shield, Trash2 } from "lucide-react";
import { deleteSession, getHealth } from "@/lib/api";
import { useSessionStore } from "@/store/sessionStore";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

export default function SettingsPage() {
  const { sessionId, sessionMeta, resetSession } = useSessionStore();
  const { resolvedTheme, setTheme } = useTheme();
  const [statusMsg, setStatusMsg] = React.useState<string | null>(null);
  const [showTech, setShowTech] = React.useState(false);
  const { data: health } = useQuery({ queryKey: ["health"], queryFn: getHealth });

  const localExpiryLabel = React.useMemo(() => {
    if (!sessionMeta?.expires_at) return "—";
    try {
      return new Date(sessionMeta.expires_at).toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      });
    } catch {
      return sessionMeta.expires_at;
    }
  }, [sessionMeta?.expires_at]);

  const handleReset = async () => {
    setStatusMsg(null);
    if (sessionId) {
      try {
        await deleteSession(sessionId);
      } catch {
        // Proceed cleanly even if previous session expired
      }
    }
    const nextId = await resetSession();
    setStatusMsg(
      nextId ? "Started a fresh, empty workspace." : "Could not reset workspace right now."
    );
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold tracking-tight">Settings</h1>
        <p className="mt-1 text-base text-muted-foreground">
          Manage your colors, privacy timer, and temporary uploaded files.
        </p>
      </div>

      {/* Appearance */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Colors &amp; Reading Mode</CardTitle>
          <CardDescription>
            Choose light warm beige (default) or dark warm brown for low-light rooms.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3">
          <Button
            type="button"
            variant={resolvedTheme !== "dark" ? "primary" : "outline"}
            size="sm"
            onClick={() => setTheme("light")}
          >
            Light Beige (Default)
          </Button>
          <Button
            type="button"
            variant={resolvedTheme === "dark" ? "primary" : "outline"}
            size="sm"
            onClick={() => setTheme("dark")}
          >
            Warm Dark Brown
          </Button>
        </CardContent>
      </Card>

      {/* Privacy & Session */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Shield className="h-4 w-4 text-success" />
            Your Private Workspace
          </CardTitle>
          <CardDescription>
            Your uploaded files stay private to this browser and clear out automatically when the timer runs out.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          <div className="rounded-xl border border-border bg-background p-4">
            <p className="text-xs font-semibold text-muted-foreground">
              Workspace clears automatically at (your local time)
            </p>
            <p className="mt-1 text-base font-bold text-foreground">{localExpiryLabel}</p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Button variant="outline" size="sm" onClick={handleReset}>
              <RefreshCw className="h-3.5 w-3.5" />
              Start Fresh Workspace
            </Button>
            <Button variant="destructive" size="sm" onClick={handleReset}>
              <Trash2 className="h-3.5 w-3.5" />
              Clear Uploaded Files
            </Button>
          </div>
          {statusMsg && <p className="text-sm font-semibold text-success">{statusMsg}</p>}
        </CardContent>
      </Card>

      {/* Collapsed Technical Details */}
      <Card>
        <button
          type="button"
          onClick={() => setShowTech((v) => !v)}
          className="flex w-full items-center justify-between p-5 text-left"
        >
          <span className="font-display text-sm font-bold">
            Technical details (for advanced users)
          </span>
          {showTech ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>
        {showTech && (
          <CardContent className="grid gap-3 border-t border-border pt-4 text-xs sm:grid-cols-2">
            <div className="rounded-xl border border-border bg-background p-3">
              <p className="text-muted-foreground">Session ID</p>
              <p className="font-tech mt-1 break-all text-foreground">
                {sessionId ?? "Not initialized"}
              </p>
            </div>
            <div className="rounded-xl border border-border bg-background p-3">
              <p className="text-muted-foreground">Query Engine &amp; AI Mode</p>
              <p className="font-tech mt-1 text-foreground">
                DuckDB {health?.duckdb_version ?? "1.1.3"} &middot;{" "}
                {health?.ai_mode === "gemini" ? health.gemini_model : "Built-in rules"}
              </p>
            </div>
          </CardContent>
        )}
      </Card>
    </div>
  );
}

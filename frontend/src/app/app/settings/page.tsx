"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, Shield, Trash2 } from "lucide-react";
import { deleteSession, getHealth } from "@/lib/api";
import { useSessionStore } from "@/store/sessionStore";
import { Badge } from "@/components/ui/badge";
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
  const [statusMsg, setStatusMsg] = React.useState<string | null>(null);
  const { data: health } = useQuery({ queryKey: ["health"], queryFn: getHealth });

  const handleReset = async () => {
    setStatusMsg(null);
    if (sessionId) {
      try {
        await deleteSession(sessionId);
      } catch {
        // Proceed with issuing a clean session even if old cookie already expired
      }
    }
    const nextId = await resetSession();
    setStatusMsg(nextId ? `Started fresh session ${nextId}` : "Failed to reset session");
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <Badge variant="outline" className="mb-2">
          Workspace Settings
        </Badge>
        <h1 className="text-2xl font-semibold tracking-tight">
          Session, AI & Privacy Controls
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Inspect your active session isolation, AI provider mode, and temporary storage
          lifecycle.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Shield className="h-4 w-4 text-secondary" />
            Session Isolation & Privacy
          </CardTitle>
          <CardDescription>
            Uploads are isolated per session using an unguessable httpOnly cookie and
            ephemeral Parquet files deleted upon expiry unless explicitly saved.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm">
          <div className="grid gap-3 rounded-lg border border-border bg-background/60 p-4 sm:grid-cols-2">
            <div>
              <p className="text-xs text-muted-foreground">Active Session ID</p>
              <p className="font-numeric mt-1 text-xs">
                {sessionId ?? "Not initialized"}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Session Expires At (UTC)</p>
              <p className="font-numeric mt-1 text-xs">
                {sessionMeta?.expires_at ?? "—"}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Button variant="outline" size="sm" onClick={handleReset}>
              <RefreshCw className="h-3.5 w-3.5" />
              Rotate Session
            </Button>
            <Button variant="destructive" size="sm" onClick={handleReset}>
              <Trash2 className="h-3.5 w-3.5" />
              Delete Session Data
            </Button>
          </div>
          {statusMsg && <p className="text-xs text-secondary">{statusMsg}</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">AI Engine Configuration</CardTitle>
          <CardDescription>
            API keys remain strictly on the backend (.env). Without a key, Built-in mode
            handles core analytics queries deterministically.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
          <div className="rounded-lg border border-border bg-background/60 p-3.5">
            <p className="text-xs text-muted-foreground">Active Mode</p>
            <p className="mt-1 font-medium">
              {health?.ai_mode === "gemini" ? "Gemini AI Mode" : "Built-in Rule Mode"}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-background/60 p-3.5">
            <p className="text-xs text-muted-foreground">Configured Model</p>
            <p className="font-numeric mt-1 text-xs">
              {health?.gemini_model ?? "gemini-2.5-flash"}
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

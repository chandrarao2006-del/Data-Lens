"use client";

import * as React from "react";
import { ChevronDown, ChevronUp, Cpu, HelpCircle, Sparkles, X } from "lucide-react";
import type { AssistantStatusResponse } from "@/lib/api";
import { Badge } from "@/components/ui/badge";

export function describeAssistantReason(status: AssistantStatusResponse): string {
  const { reason, model } = status;
  switch (reason) {
    case "ok":
      return `Connected to Gemini AI (${model}).`;
    case "no_key":
      return "Using Basic mode because no Gemini API key is saved on the server yet.";
    case "invalid_key":
      return "Using Basic mode because Google rejected the API key. Check that the key is active and copied completely.";
    case "model_not_found":
      return `Using Basic mode because model "${model}" was not found or is not available for this key.`;
    case "quota":
      return "Using Basic mode right now because the Gemini account reached its usage limit. Try again shortly.";
    case "timeout":
      return "Using Basic mode because Gemini took too long to reply. Try again shortly.";
    case "bad_request":
      return "Using Basic mode because Gemini rejected the request format or settings.";
    case "unreachable":
      return "Using Basic mode because the server could not reach Google over the network.";
    default:
      return "Using Basic mode right now because Gemini could not be reached.";
  }
}

interface AssistantStatusBadgeProps {
  status: AssistantStatusResponse;
}

export function AssistantStatusBadge({ status }: AssistantStatusBadgeProps) {
  const [open, setOpen] = React.useState(false);
  const [showTech, setShowTech] = React.useState(false);
  const containerRef = React.useRef<HTMLDivElement | null>(null);

  React.useEffect(() => {
    if (!open) return;
    const onDocMouseDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocMouseDown);
    return () => document.removeEventListener("mousedown", onDocMouseDown);
  }, [open]);

  if (status.mode === "ai") {
    return (
      <Badge variant="primary">
        <Sparkles className="h-3 w-3" />
        AI Mode
      </Badge>
    );
  }

  return (
    <div ref={containerRef} className="relative inline-flex items-center gap-1">
      <Badge variant="secondary">
        <Cpu className="h-3 w-3" />
        Basic mode
      </Badge>
      <button
        type="button"
        aria-label="Why is AI in Basic mode?"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-border bg-card text-muted-foreground hover:border-primary hover:text-accent-text transition-colors"
      >
        <HelpCircle className="h-3.5 w-3.5" />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label="Gemini connection details"
          className="absolute right-0 top-7 z-50 w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-border bg-card p-3.5 text-left text-xs text-foreground shadow-xl"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="font-display font-bold text-foreground">
              Why Basic mode is active
            </span>
            <button
              type="button"
              aria-label="Close AI status details"
              onClick={() => setOpen(false)}
              className="rounded p-0.5 text-muted-foreground hover:bg-accent"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          <p className="leading-relaxed text-muted-foreground">
            {describeAssistantReason(status)}
          </p>

          {(status.http_status || status.error_code || status.error_message) && (
            <div className="mt-2.5 space-y-1 rounded-lg border border-border bg-background p-2.5 text-[11px]">
              <p className="font-semibold text-foreground">
                Reply from Google:{" "}
                {status.http_status ? `HTTP ${status.http_status}` : "No HTTP status"}
                {status.error_code ? ` (${status.error_code})` : ""}
              </p>
              {status.error_message && (
                <p className="break-words text-muted-foreground">{status.error_message}</p>
              )}
            </div>
          )}

          <div className="mt-2.5 border-t border-border pt-2">
            <button
              type="button"
              onClick={() => setShowTech((v) => !v)}
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-accent-text hover:underline"
            >
              {showTech ? (
                <ChevronUp className="h-3 w-3" />
              ) : (
                <ChevronDown className="h-3 w-3" />
              )}
              Technical details
            </button>

            {showTech && (
              <div className="font-tech mt-2 space-y-1 rounded-lg border border-border bg-background p-2 text-[10px] text-muted-foreground">
                <p>mode: {status.mode}</p>
                <p>model: {status.model}</p>
                <p>reason: {status.reason}</p>
                <p>http_status: {status.http_status ?? "none"}</p>
                <p>error_code: {status.error_code ?? "none"}</p>
                <p>key_prefix_kind: {status.key_prefix_kind}</p>
                <p>auth_method_tried: {status.auth_method_tried ?? "none"}</p>
                {status.attempts && status.attempts.length > 0 && (
                  <div className="mt-1 border-t border-border pt-1">
                    <p className="font-semibold text-foreground">Checks:</p>
                    {status.attempts.map((a) => (
                      <p key={a.method} className="break-words">
                        {a.method}: {a.ok ? "ok" : `${a.reason} (${a.http_status ?? a.error_code ?? "err"})`}
                      </p>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

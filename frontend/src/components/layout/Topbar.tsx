"use client";

import * as React from "react";
import { useTheme } from "next-themes";
import { useQuery } from "@tanstack/react-query";
import { Moon, Search, ShieldCheck, Sun } from "lucide-react";
import { getAssistantStatus, getHealth } from "@/lib/api";
import { useSessionStore } from "@/store/sessionStore";
import { AssistantStatusBadge } from "@/components/assistant/AssistantStatusBadge";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

export function Topbar() {
  const { resolvedTheme, setTheme } = useTheme();
  const [mounted, setMounted] = React.useState(false);
  const { sessionId, setCommandPaletteOpen } = useSessionStore();

  React.useEffect(() => {
    setMounted(true);
  }, []);

  const { data: health, isError } = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    refetchInterval: 60_000,
  });

  const { data: assistantStatus } = useQuery({
    queryKey: ["assistant-status"],
    queryFn: getAssistantStatus,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
    retry: 1,
  });

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-card/90 px-4 backdrop-blur-sm md:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          aria-label="Open menu"
          className="rounded-lg border border-border bg-background px-2.5 py-1.5 text-xs font-semibold text-foreground md:hidden"
        >
          Menu
        </button>
        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          className="flex items-center gap-2 rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-medium text-muted-foreground hover:border-primary hover:text-foreground transition-colors"
        >
          <Search className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Go to a page...</span>
          <span className="sm:hidden">Search...</span>
          <kbd className="ml-2 rounded border border-border bg-card px-1.5 py-0.5 text-[10px] text-muted-foreground">
            Ctrl+K
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2.5">
        {isError ? (
          <Badge variant="destructive">Offline</Badge>
        ) : assistantStatus ? (
          <AssistantStatusBadge status={assistantStatus} />
        ) : health ? (
          <Badge variant="outline">Checking AI...</Badge>
        ) : (
          <Badge variant="outline">Starting up...</Badge>
        )}

        {sessionId && (
          <Badge
            variant="outline"
            title="Your files stay in a private temporary workspace."
            className="hidden lg:inline-flex text-xs"
          >
            <ShieldCheck className="h-3.5 w-3.5 text-success" />
            Private Workspace
          </Badge>
        )}

        <Button
          variant="ghost"
          size="icon"
          aria-label="Switch light or dark colors"
          onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
        >
          {mounted && resolvedTheme === "dark" ? (
            <Sun className="h-4 w-4" />
          ) : (
            <Moon className="h-4 w-4" />
          )}
        </Button>
      </div>
    </header>
  );
}

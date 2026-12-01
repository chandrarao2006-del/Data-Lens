"use client";

import * as React from "react";
import { useTheme } from "next-themes";
import { useQuery } from "@tanstack/react-query";
import { Moon, Search, ShieldCheck, Sparkles, Sun, Cpu } from "lucide-react";
import { getHealth } from "@/lib/api";
import { useSessionStore } from "@/store/sessionStore";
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

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-border bg-card/40 px-4 backdrop-blur-sm md:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          aria-label="Open navigation menu"
          className="rounded-lg border border-border bg-background/60 px-2.5 py-1.5 text-xs font-medium text-foreground md:hidden"
        >
          Menu
        </button>
        <button
          type="button"
          onClick={() => setCommandPaletteOpen(true)}
          className="flex items-center gap-2 rounded-lg border border-border bg-background/60 px-3 py-1.5 text-xs text-muted-foreground hover:border-primary/40 hover:text-foreground transition-colors"
        >
          <Search className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Jump to page or action...</span>
          <span className="sm:hidden">Search...</span>
          <kbd className="ml-2 rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
            Ctrl+K
          </kbd>
        </button>
      </div>

      <div className="flex items-center gap-2.5">
        {isError ? (
          <Badge variant="destructive">API Offline</Badge>
        ) : health ? (
          <>
            <Badge variant={health.ai_mode === "gemini" ? "primary" : "secondary"}>
              {health.ai_mode === "gemini" ? (
                <>
                  <Sparkles className="h-3 w-3" />
                  AI Mode
                </>
              ) : (
                <>
                  <Cpu className="h-3 w-3" />
                  Built-in Mode
                </>
              )}
            </Badge>
            <Badge variant="outline" className="hidden md:inline-flex font-mono text-[11px]">
              DuckDB {health.duckdb_version}
            </Badge>
          </>
        ) : (
          <Badge variant="outline">Connecting...</Badge>
        )}

        {sessionId && (
          <Badge
            variant="outline"
            title={`Isolated session: ${sessionId}`}
            className="hidden lg:inline-flex font-mono text-[11px]"
          >
            <ShieldCheck className="h-3 w-3 text-secondary" />
            Session {sessionId.slice(0, 8)}
          </Badge>
        )}

        <Button
          variant="ghost"
          size="icon"
          aria-label="Toggle color theme"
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

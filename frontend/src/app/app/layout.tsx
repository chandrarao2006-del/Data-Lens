"use client";

import * as React from "react";
import { Sidebar } from "@/components/layout/Sidebar";
import { Topbar } from "@/components/layout/Topbar";
import { CommandPalette } from "@/components/layout/CommandPalette";
import { useSessionStore } from "@/store/sessionStore";

// Session-scoped App Shell
export default function AppShellLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { ensureSession, sessionError } = useSessionStore();

  React.useEffect(() => {
    void ensureSession();
  }, [ensureSession]);

  return (
    <div className="flex h-screen overflow-hidden bg-background text-foreground">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <Topbar />
        {sessionError && (
          <div
            role="alert"
            className="border-b border-warning/30 bg-warning/10 px-6 py-2 text-xs text-warning"
          >
            Backend session notice: {sessionError}. Ensure the FastAPI server is running
            on port 8000.
          </div>
        )}
        <main className="flex-1 overflow-y-auto p-4 md:p-6">{children}</main>
      </div>
      <CommandPalette />
    </div>
  );
}

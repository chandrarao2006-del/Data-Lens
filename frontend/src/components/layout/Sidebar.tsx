"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BarChart3,
  ChevronLeft,
  ChevronRight,
  Database,
  FileSpreadsheet,
  GitBranch,
  Home,
  LayoutDashboard,
  MessageSquareText,
  Settings,
  TrendingUp,
  Upload,
  Users,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useSessionStore } from "@/store/sessionStore";

export const APP_NAV_ITEMS = [
  { href: "/app", label: "Overview", icon: LayoutDashboard },
  { href: "/app/upload", label: "Upload Dataset", icon: Upload },
  { href: "/app/explorer", label: "Data Explorer", icon: Database },
  { href: "/app/relationships", label: "Relationships", icon: GitBranch },
  { href: "/app/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/app/entities", label: "Entity Intelligence", icon: Users },
  { href: "/app/forecasting", label: "Forecasting", icon: TrendingUp },
  { href: "/app/assistant", label: "AI Assistant", icon: MessageSquareText },
  { href: "/app/reports", label: "Reports", icon: FileSpreadsheet },
  { href: "/app/settings", label: "Settings", icon: Settings },
] as const;

export function Sidebar() {
  const pathname = usePathname();
  const { sidebarCollapsed, toggleSidebar } = useSessionStore();

  return (
    <aside
      aria-label="Primary sidebar"
      className={cn(
        "hidden h-screen flex-col border-r border-border bg-card/60 backdrop-blur-sm transition-all duration-200 md:flex",
        sidebarCollapsed ? "w-[72px]" : "w-64"
      )}
    >
      <div className="flex h-14 items-center justify-between border-b border-border px-4">
        <Link
          href="/"
          className="flex items-center gap-2.5 overflow-hidden text-foreground"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground font-semibold text-sm">
            DL
          </div>
          {!sidebarCollapsed && (
            <div className="flex flex-col leading-tight">
              <span className="text-sm font-semibold tracking-tight">
                Data Lens
              </span>
              <span className="text-[11px] text-muted-foreground">
                Universal BI
              </span>
            </div>
          )}
        </Link>
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
        >
          {sidebarCollapsed ? (
            <ChevronRight className="h-4 w-4" />
          ) : (
            <ChevronLeft className="h-4 w-4" />
          )}
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
        {APP_NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active =
            item.href === "/app"
              ? pathname === "/app"
              : pathname.startsWith(item.href);

          return (
            <Link
              key={item.href}
              href={item.href}
              title={sidebarCollapsed ? item.label : undefined}
              className={cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                active
                  ? "bg-primary/15 text-primary"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground",
                sidebarCollapsed && "justify-center px-2"
              )}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!sidebarCollapsed && <span className="truncate">{item.label}</span>}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-border p-2.5">
        <Link
          href="/"
          title={sidebarCollapsed ? "Back to Landing" : undefined}
          className={cn(
            "flex items-center gap-3 rounded-lg px-3 py-2 text-xs font-medium text-muted-foreground hover:bg-accent hover:text-foreground transition-colors",
            sidebarCollapsed && "justify-center px-2"
          )}
        >
          <Home className="h-4 w-4 shrink-0" />
          {!sidebarCollapsed && <span>Product Home</span>}
        </Link>
      </div>
    </aside>
  );
}

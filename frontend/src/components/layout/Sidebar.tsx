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
import { DataLensLogo } from "@/components/brand/DataLensLogo";
import { useSessionStore } from "@/store/sessionStore";

export const APP_NAV_ITEMS = [
  { href: "/app", label: "Home", icon: LayoutDashboard },
  { href: "/app/upload", label: "Add Data", icon: Upload },
  { href: "/app/explorer", label: "Understand Data", icon: Database },
  { href: "/app/relationships", label: "Connect Tables", icon: GitBranch },
  { href: "/app/analytics", label: "Charts & Numbers", icon: BarChart3 },
  { href: "/app/entities", label: "Customers", icon: Users },
  { href: "/app/forecasting", label: "Future Prediction", icon: TrendingUp },
  { href: "/app/assistant", label: "Ask Questions", icon: MessageSquareText },
  { href: "/app/reports", label: "Reports", icon: FileSpreadsheet },
  { href: "/app/settings", label: "Settings", icon: Settings },
] as const;

export function Sidebar() {
  const pathname = usePathname();
  const { sidebarCollapsed, toggleSidebar } = useSessionStore();

  return (
    <aside
      aria-label="Main navigation"
      className={cn(
        "hidden h-screen flex-col border-r border-border bg-card transition-all duration-200 md:flex",
        sidebarCollapsed ? "w-[72px]" : "w-64"
      )}
    >
      <div className="flex h-14 items-center justify-between border-b border-border px-3.5">
        <Link
          href="/"
          className="flex items-center overflow-hidden text-foreground"
        >
          <DataLensLogo
            variant={sidebarCollapsed ? "mark" : "full"}
            size={30}
          />
        </Link>
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={sidebarCollapsed ? "Expand menu" : "Collapse menu"}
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
                "flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-semibold transition-colors",
                active
                  ? "bg-primary/20 text-accent-text"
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
          title={sidebarCollapsed ? "Welcome Page" : undefined}
          className={cn(
            "flex items-center gap-3 rounded-xl px-3 py-2 text-xs font-semibold text-muted-foreground hover:bg-accent hover:text-foreground transition-colors",
            sidebarCollapsed && "justify-center px-2"
          )}
        >
          <Home className="h-4 w-4 shrink-0" />
          {!sidebarCollapsed && <span>Welcome Page</span>}
        </Link>
      </div>
    </aside>
  );
}

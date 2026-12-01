"use client";

import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  FileUp,
  Layers,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import { deleteSessionTable, getSessionTables } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useSessionStore } from "@/store/sessionStore";

export default function OverviewPage() {
  const queryClient = useQueryClient();
  const { sessionId, activeTableId, setActiveTableId, sessionMeta } = useSessionStore();

  const { data: tablesResp, isLoading } = useQuery({
    queryKey: ["session-tables", sessionId],
    queryFn: () => getSessionTables(sessionId!),
    enabled: Boolean(sessionId),
  });

  const tables = tablesResp?.tables ?? [];

  const handleDeleteTable = async (tableId: string) => {
    if (!sessionId) return;
    await deleteSessionTable(sessionId, tableId);
    if (activeTableId === tableId) {
      setActiveTableId(null);
    }
    await queryClient.invalidateQueries({ queryKey: ["session-tables", sessionId] });
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <Badge variant="outline" className="mb-2">
            Workspace Overview
          </Badge>
          <h1 className="text-2xl font-semibold tracking-tight">
            {tables.length > 0 ? "Session Datasets Ready" : "Ready to analyse your data"}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {tables.length > 0
              ? "Inspect loaded tables below or continue to Upload to add more files for multi-table analysis."
              : "Upload any tabular file to unlock schema profiling, adaptive KPIs, insights, forecasting, and AI Q&A."}
          </p>
        </div>

        <Link
          href="/app/upload"
          className="inline-flex h-10 shrink-0 items-center gap-2 rounded-lg bg-primary px-5 text-sm font-medium text-primary-foreground shadow-sm hover:bg-primary/90 transition-colors"
        >
          <FileUp className="h-4 w-4" />
          Upload Dataset
          <ArrowRight className="h-4 w-4" />
        </Link>
      </div>

      {isLoading ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            Loading session datasets...
          </CardContent>
        </Card>
      ) : tables.length === 0 ? (
        /* Onboarding Empty State (zero fake KPIs) */
        <Card className="border-dashed">
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/15 text-primary">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>No dataset loaded in this session</CardTitle>
                <CardDescription>
                  KPIs, charts, and capabilities appear automatically once your data is
                  profiled—never invented in advance.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="grid gap-4 md:grid-cols-3">
            <div className="rounded-lg border border-border bg-background/60 p-4">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Layers className="h-4 w-4 text-primary" />
                1. Universal Schema
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                CSV, Excel, JSON, Parquet, and ZIP files are profiled across physical
                types, semantic roles, and domain.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-background/60 p-4">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Sparkles className="h-4 w-4 text-secondary" />
                2. Adaptive Modules
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                Features unlock based on the roles present in your file, with clear
                explanations when a column is missing.
              </p>
            </div>
            <div className="rounded-lg border border-border bg-background/60 p-4">
              <div className="flex items-center gap-2 text-sm font-medium">
                <ShieldCheck className="h-4 w-4 text-secondary" />
                3. Ephemeral Isolation
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">
                Protected by an httpOnly cookie token. Raw uploads stay untouched while
                cleaning runs on a reversible copy.
              </p>
            </div>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {tables.map((table) => (
            <Card key={table.table_id}>
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-2">
                      <FileSpreadsheet className="h-4 w-4 text-primary" />
                      <CardTitle>{table.display_name}</CardTitle>
                    </div>
                    <CardDescription className="mt-1">
                      Source: {table.source_filename}
                    </CardDescription>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="secondary">{table.source_format.toUpperCase()}</Badge>
                    {table.is_demo_data && <Badge variant="warning">Demo data</Badge>}
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-3 rounded-lg border border-border bg-background/60 p-3 text-xs">
                  <div>
                    <span className="text-muted-foreground">Rows</span>
                    <p className="font-numeric mt-0.5 text-base font-semibold">
                      {table.row_count.toLocaleString()}
                    </p>
                  </div>
                  <div>
                    <span className="text-muted-foreground">Columns</span>
                    <p className="font-numeric mt-0.5 text-base font-semibold">
                      {table.column_count}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {table.columns.slice(0, 8).map((col) => (
                    <Badge key={col.name} variant="outline" className="text-[11px]">
                      {col.name}
                    </Badge>
                  ))}
                  {table.columns.length > 8 && (
                    <Badge variant="outline" className="text-[11px]">
                      +{table.columns.length - 8} more
                    </Badge>
                  )}
                </div>

                <div className="flex items-center justify-between pt-1">
                  <span className="text-xs text-muted-foreground">
                    {table.changelog.length} normalization step(s)
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => handleDeleteTable(table.table_id)}
                  >
                    <Trash2 className="h-3.5 w-3.5 text-destructive" />
                    Remove
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {/* Active Session Status Card */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium text-muted-foreground">
            Active Session Status
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 text-sm">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-secondary" />
            <span>
              Session ID:{" "}
              <code className="font-numeric rounded bg-muted px-2 py-0.5 text-xs">
                {sessionId ?? "Initializing..."}
              </code>
            </span>
          </div>
          <div className="flex items-center gap-4 text-xs text-muted-foreground">
            <span>
              Tables loaded:{" "}
              <strong className="font-numeric text-foreground">
                {tables.length || (sessionMeta?.table_count ?? 0)}
              </strong>
            </span>
            <span>Storage: Ephemeral Parquet</span>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

"use client";

import * as React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Database,
  FileSpreadsheet,
  FileUp,
  Loader2,
  Sparkles,
  Trash2,
} from "lucide-react";
import { deleteSessionTable, getSessionTables, loadDemoPreset } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { GuidedTour } from "@/components/layout/GuidedTour";
import { useSessionStore } from "@/store/sessionStore";

const THREE_STEP_GUIDE = [
  {
    step: "1",
    title: "Add your file",
    detail: "Pick any CSV or Excel file from your computer, or try a practice sample.",
  },
  {
    step: "2",
    title: "See what we found",
    detail: "We check how clean your data is and build charts using your own column names.",
  },
  {
    step: "3",
    title: "Ask questions",
    detail: "Ask anything in simple words and download a report to keep or share.",
  },
];

export default function HomeOverviewPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { sessionId, activeTableId, setActiveTableId, ensureSession } = useSessionStore();
  const [tryingSample, setTryingSample] = React.useState(false);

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

  const handleTrySample = async () => {
    setTryingSample(true);
    try {
      const sid = sessionId ?? (await ensureSession());
      if (!sid) return;
      const res = await loadDemoPreset(sid, "superstore_retail");
      if (res.tables.length > 0) {
        setActiveTableId(res.tables[0].table_id);
      }
      await queryClient.invalidateQueries({ queryKey: ["session-tables", sid] });
      router.push("/app/analytics");
    } finally {
      setTryingSample(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <GuidedTour />

      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight">
            {tables.length > 0 ? "Your files are ready" : "Welcome to Data Lens"}
          </h1>
          <p className="mt-1 text-base text-muted-foreground">
            {tables.length > 0
              ? "Pick a file below to check your numbers, explore charts, or ask questions."
              : "Upload a file and we will show you what is inside."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Link href="/app/upload">
            <Button type="button" size="lg">
              <FileUp className="h-4 w-4" />
              Add your file
            </Button>
          </Link>
          <Button
            type="button"
            variant="outline"
            size="lg"
            onClick={handleTrySample}
            disabled={tryingSample}
          >
            {tryingSample ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Sparkles className="h-4 w-4 text-accent-text" />
            )}
            Try a sample
          </Button>
        </div>
      </div>

      {/* Clear 3-Step Guide */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">3 simple steps</CardTitle>
          <CardDescription>
            No coding needed. Follow these steps from left to right.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-3">
          {THREE_STEP_GUIDE.map((item) => (
            <div
              key={item.step}
              className="rounded-xl border border-border bg-background p-4"
            >
              <div className="flex items-center gap-2.5">
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary font-display text-xs font-bold text-primary-foreground">
                  {item.step}
                </span>
                <span className="font-display text-sm font-bold">{item.title}</span>
              </div>
              <p className="mt-2 text-sm text-muted-foreground">{item.detail}</p>
            </div>
          ))}
        </CardContent>
      </Card>

      {isLoading ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            Checking your workspace...
          </CardContent>
        </Card>
      ) : tables.length === 0 ? (
        <Card className="border-dashed">
          <CardContent className="flex flex-col items-center justify-center gap-3 py-10 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary/15 text-accent-text">
              <Database className="h-6 w-6" />
            </div>
            <h2 className="font-display text-lg font-bold">No files added yet</h2>
            <p className="max-w-md text-sm text-muted-foreground">
              Click <strong>Add your file</strong> to upload a CSV or Excel sheet, or click{" "}
              <strong>Try a sample</strong> to test with Retail Sales right away.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {tables.map((table) => (
            <Card key={table.table_id}>
              <CardHeader>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <FileSpreadsheet className="h-4 w-4 text-accent-text" />
                      <CardTitle className="text-base">{table.display_name}</CardTitle>
                      {table.is_demo_data && <Badge variant="warning">Demo data</Badge>}
                    </div>
                    <CardDescription className="mt-1">
                      {table.row_count.toLocaleString()} rows &middot; {table.column_count} columns
                    </CardDescription>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${table.display_name}`}
                    onClick={() => handleDeleteTable(table.table_id)}
                  >
                    <Trash2 className="h-4 w-4 text-muted-foreground hover:text-destructive" />
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                <Link
                  href="/app/analytics"
                  onClick={() => setActiveTableId(table.table_id)}
                >
                  <Button type="button" size="sm">
                    View Charts &amp; Numbers
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
                <Link
                  href="/app/explorer"
                  onClick={() => setActiveTableId(table.table_id)}
                >
                  <Button type="button" variant="outline" size="sm">
                    Understand Data
                  </Button>
                </Link>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  CheckCircle2,
  Database,
  Download,
  FileSpreadsheet,
  FileText,
  FileUp,
  Loader2,
} from "lucide-react";
import {
  downloadPdfReport,
  downloadSanitizedCsv,
  getOverviewAnalytics,
  getSessionTables,
  getSmartInsights,
  getTableProfile,
} from "@/lib/api";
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

export default function ReportsPage() {
  const { sessionId, activeTableId, setActiveTableId } = useSessionStore();
  const [includeInsights, setIncludeInsights] = React.useState(true);
  const [includeForecast, setIncludeForecast] = React.useState(true);
  const [downloadingPdf, setDownloadingPdf] = React.useState(false);
  const [downloadingCsv, setDownloadingCsv] = React.useState(false);
  const [statusMessage, setStatusMessage] = React.useState<string | null>(null);

  const { data: tablesResp, isLoading: tablesLoading } = useQuery({
    queryKey: ["session-tables", sessionId],
    queryFn: () => getSessionTables(sessionId!),
    enabled: Boolean(sessionId),
  });
  const tables = React.useMemo(() => tablesResp?.tables ?? [], [tablesResp]);

  const effectiveTableId =
    activeTableId && tables.some((t) => t.table_id === activeTableId)
      ? activeTableId
      : tables[0]?.table_id ?? null;

  const { data: profile } = useQuery({
    queryKey: ["table-profile", sessionId, effectiveTableId],
    queryFn: () => getTableProfile(sessionId!, effectiveTableId!),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  const { data: overview } = useQuery({
    queryKey: ["overview-analytics", sessionId, effectiveTableId, "report-preview"],
    queryFn: () => getOverviewAnalytics(sessionId!, effectiveTableId!, {}),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  const { data: insights } = useQuery({
    queryKey: ["smart-insights", sessionId, effectiveTableId, "report-preview"],
    queryFn: () => getSmartInsights(sessionId!, effectiveTableId!, {}),
    enabled: Boolean(sessionId && effectiveTableId && includeInsights),
  });

  const triggerDownload = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleExportPdf = async () => {
    if (!sessionId || !effectiveTableId) return;
    setDownloadingPdf(true);
    setStatusMessage(null);
    try {
      const blob = await downloadPdfReport(sessionId, effectiveTableId, {
        include_insights: includeInsights,
        include_forecast: includeForecast,
        forecast_frequency: "M",
        forecast_horizon: 6,
      });
      triggerDownload(blob, `${profile?.display_name ?? "datalens"}_report.pdf`);
      setStatusMessage("Your PDF report is downloaded.");
    } finally {
      setDownloadingPdf(false);
    }
  };

  const handleExportCsv = async () => {
    if (!sessionId || !effectiveTableId) return;
    setDownloadingCsv(true);
    setStatusMessage(null);
    try {
      const blob = await downloadSanitizedCsv(sessionId, effectiveTableId, {});
      triggerDownload(blob, `${profile?.display_name ?? "datalens"}_export.csv`);
      setStatusMessage("Your clean spreadsheet file is downloaded.");
    } finally {
      setDownloadingCsv(false);
    }
  };

  if (!sessionId || (!tablesLoading && tables.length === 0)) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <FileText className="h-5 w-5 text-accent-text" />
            Reports
          </CardTitle>
          <CardDescription>
            Add a file first so we can build a report you can save and share.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/app/upload">
            <Button type="button">
              <FileUp className="h-4 w-4" />
              Add your file
            </Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight">Reports</h1>
          <p className="mt-1 text-base text-muted-foreground">
            Download a clean PDF summary of your findings or save your tidied data as a spreadsheet.
          </p>
        </div>

        {tables.length > 0 && (
          <div className="flex items-center gap-2 rounded-xl border border-border bg-card px-3 py-1.5">
            <Database className="h-4 w-4 text-muted-foreground" />
            <select
              aria-label="Choose a file"
              value={effectiveTableId ?? ""}
              onChange={(e) => setActiveTableId(e.target.value)}
              className="bg-transparent text-sm font-semibold focus:outline-none"
            >
              {tables.map((t) => (
                <option key={t.table_id} value={t.table_id} className="bg-card">
                  {t.display_name} ({t.row_count.toLocaleString()} rows)
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">What to include in your report</CardTitle>
          <CardDescription>
            Every number inside your download comes directly from your file.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-6 text-sm">
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={includeInsights}
                onChange={(e) => setIncludeInsights(e.target.checked)}
                className="h-4 w-4 accent-[#E8742A]"
              />
              Include key findings &amp; tips
            </label>
            <label className="flex cursor-pointer items-center gap-2">
              <input
                type="checkbox"
                checked={includeForecast}
                onChange={(e) => setIncludeForecast(e.target.checked)}
                className="h-4 w-4 accent-[#E8742A]"
              />
              Include future prediction (if dates exist)
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Button type="button" onClick={handleExportPdf} disabled={downloadingPdf}>
              {downloadingPdf ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Download className="h-4 w-4" />
              )}
              Download PDF Report
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={handleExportCsv}
              disabled={downloadingCsv}
            >
              {downloadingCsv ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <FileSpreadsheet className="h-4 w-4" />
              )}
              Download Clean Spreadsheet (CSV)
            </Button>
          </div>

          {statusMessage && (
            <p className="flex items-center gap-1.5 text-sm font-semibold text-success">
              <CheckCircle2 className="h-4 w-4" />
              {statusMessage}
            </p>
          )}
        </CardContent>
      </Card>

      {profile && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-base">
                  Report Preview: {profile.display_name}
                </CardTitle>
                <CardDescription>
                  {profile.domain.label} &middot; {profile.row_count.toLocaleString()} rows &middot;{" "}
                  {profile.column_count} columns
                </CardDescription>
              </div>
              {profile.is_demo_data && <Badge variant="warning">Demo data</Badge>}
            </div>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-border bg-background p-4">
              <p className="text-xs font-semibold text-muted-foreground">How clean is your data?</p>
              <p className="mt-1 font-display text-2xl font-bold">
                {profile.quality.overall_score.toFixed(1)} / 100
              </p>
              <p className="text-xs text-muted-foreground">{profile.quality.grade}</p>
            </div>
            <div className="rounded-xl border border-border bg-background p-4">
              <p className="text-xs font-semibold text-muted-foreground">Key numbers</p>
              <p className="mt-1 font-display text-2xl font-bold">{overview?.kpis.length ?? 0}</p>
              <p className="text-xs text-muted-foreground">Included automatically</p>
            </div>
            <div className="rounded-xl border border-border bg-background p-4">
              <p className="text-xs font-semibold text-muted-foreground">Findings included</p>
              <p className="mt-1 font-display text-2xl font-bold">
                {includeInsights ? insights?.insights.length ?? 0 : "None"}
              </p>
              <p className="text-xs text-muted-foreground">Plain-language highlights</p>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

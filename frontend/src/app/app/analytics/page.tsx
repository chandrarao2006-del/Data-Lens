"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  Calendar,
  Database,
  FileUp,
  Filter,
  Loader2,
  Lock,
  RotateCcw,
} from "lucide-react";
import {
  getOverviewAnalytics,
  getSessionTables,
  type GlobalFilterSpec,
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
import { HowCalculatedPopover } from "@/components/analytics/HowCalculatedPopover";
import { OverviewChartCard } from "@/components/analytics/OverviewChartCard";
import { ComparisonsTab } from "@/components/analytics/ComparisonsTab";
import { InsightsTab } from "@/components/analytics/InsightsTab";

export default function AnalyticsPage() {
  const { sessionId, activeTableId, setActiveTableId } = useSessionStore();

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

  const [dateStart, setDateStart] = React.useState("");
  const [dateEnd, setDateEnd] = React.useState("");
  const [catFilters, setCatFilters] = React.useState<Record<string, string[]>>({});
  const [activeTab, setActiveTab] = React.useState<"overview" | "compare" | "insights">("overview");

  React.useEffect(() => {
    setDateStart("");
    setDateEnd("");
    setCatFilters({});
  }, [effectiveTableId]);

  const filterSpec: GlobalFilterSpec = React.useMemo(
    () => ({
      date_start: dateStart || null,
      date_end: dateEnd || null,
      categorical_filters: catFilters,
    }),
    [dateStart, dateEnd, catFilters]
  );

  const { data: analytics, isLoading: analyticsLoading } = useQuery({
    queryKey: ["overview-analytics", sessionId, effectiveTableId, filterSpec],
    queryFn: () => getOverviewAnalytics(sessionId!, effectiveTableId!, filterSpec),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  const hasActiveFilters =
    Boolean(dateStart || dateEnd) ||
    Object.values(catFilters).some((arr) => arr.length > 0);

  const clearAllFilters = () => {
    setDateStart("");
    setDateEnd("");
    setCatFilters({});
  };

  if (tablesLoading) {
    return (
      <div className="mx-auto max-w-6xl py-12 text-center text-sm text-muted-foreground">
        Loading session datasets...
      </div>
    );
  }

  if (tables.length === 0) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <Badge variant="outline">Adaptive Analytics</Badge>
        <Card className="border-dashed">
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/15 text-primary">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>No dataset loaded yet</CardTitle>
                <CardDescription>
                  Upload a dataset first to generate domain-adaptive KPIs, filters, and
                  DuckDB-backed charts.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <Link
              href="/app/upload"
              className="inline-flex h-9 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
            >
              <FileUp className="h-4 w-4" />
              Upload Dataset
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Badge variant="outline">DuckDB Analytics</Badge>
            {analytics && (
              <Badge variant="secondary">{analytics.domain_label}</Badge>
            )}
            {analytics?.meta.is_demo_data && (
              <Badge variant="warning">Demo data</Badge>
            )}
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">
            {analytics ? analytics.display_name : "Adaptive Analytics"}
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            KPIs and charts adapt strictly to your schema&apos;s own column labels and
            detected roles.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Select table for analytics"
            value={effectiveTableId ?? ""}
            onChange={(e) => setActiveTableId(e.target.value)}
            className="h-9 rounded-lg border border-border bg-card px-3 text-sm"
          >
            {tables.map((t) => (
              <option key={t.table_id} value={t.table_id}>
                {t.display_name} ({t.row_count.toLocaleString()} rows)
              </option>
            ))}
          </select>
          {analytics && (
            <HowCalculatedPopover
              title="Dashboard Overview Audit"
              calculationDescription={analytics.meta.calculation_description}
              rowsUsed={analytics.meta.rows_used}
              totalRows={analytics.meta.total_rows}
              columnsUsed={analytics.meta.columns_used}
              filtersApplied={analytics.meta.filters_applied}
            />
          )}
        </div>
      </div>

      {/* Global Filter Bar */}
      {analytics && (analytics.date_bounds || analytics.filter_facets.length > 0) && (
        <Card>
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Filter className="h-4 w-4 text-primary" />
                <span>Global Filters</span>
                <Badge variant="outline" className="font-numeric text-[11px]">
                  {analytics.rows_matched.toLocaleString()} /{" "}
                  {analytics.total_rows.toLocaleString()} rows
                </Badge>
              </div>
              <div className="flex items-center gap-3">
                {analytics.date_bounds && (
                  <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <Calendar className="h-3.5 w-3.5 text-secondary" />
                    Latest in dataset:{" "}
                    <strong className="font-numeric text-foreground">
                      {analytics.date_bounds.max_date}
                    </strong>
                  </span>
                )}
                {hasActiveFilters && (
                  <Button type="button" variant="ghost" size="sm" onClick={clearAllFilters}>
                    <RotateCcw className="h-3.5 w-3.5" />
                    Clear Filters
                  </Button>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent className="flex flex-wrap items-end gap-3">
            {analytics.date_bounds && (
              <>
                <div>
                  <label
                    htmlFor="filter-date-start"
                    className="mb-1 block text-[11px] text-muted-foreground"
                  >
                    {analytics.date_bounds.column} (From)
                  </label>
                  <input
                    id="filter-date-start"
                    type="date"
                    min={analytics.date_bounds.min_date}
                    max={analytics.date_bounds.max_date}
                    value={dateStart}
                    onChange={(e) => setDateStart(e.target.value)}
                    className="font-numeric h-8 rounded-md border border-border bg-background px-2 text-xs"
                  />
                </div>
                <div>
                  <label
                    htmlFor="filter-date-end"
                    className="mb-1 block text-[11px] text-muted-foreground"
                  >
                    {analytics.date_bounds.column} (To)
                  </label>
                  <input
                    id="filter-date-end"
                    type="date"
                    min={analytics.date_bounds.min_date}
                    max={analytics.date_bounds.max_date}
                    value={dateEnd}
                    onChange={(e) => setDateEnd(e.target.value)}
                    className="font-numeric h-8 rounded-md border border-border bg-background px-2 text-xs"
                  />
                </div>
              </>
            )}

            {analytics.filter_facets.map((facet) => {
              const selectedVal = catFilters[facet.column]?.[0] ?? "";
              return (
                <div key={facet.column}>
                  <label
                    htmlFor={`facet-${facet.column}`}
                    className="mb-1 block text-[11px] text-muted-foreground"
                  >
                    {facet.column}
                  </label>
                  <select
                    id={`facet-${facet.column}`}
                    aria-label={`Filter by ${facet.column}`}
                    value={selectedVal}
                    onChange={(e) => {
                      const val = e.target.value;
                      setCatFilters((prev) => {
                        const next = { ...prev };
                        if (!val) {
                          delete next[facet.column];
                        } else {
                          next[facet.column] = [val];
                        }
                        return next;
                      });
                    }}
                    className="h-8 min-w-[140px] rounded-md border border-border bg-background px-2.5 text-xs"
                  >
                    <option value="">All ({facet.total_distinct})</option>
                    {facet.values.map((v) => (
                      <option key={v} value={v}>
                        {v}
                      </option>
                    ))}
                  </select>
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}

      {analyticsLoading || !analytics ? (
        <Card>
          <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Computing metrics in DuckDB...
          </CardContent>
        </Card>
      ) : analytics.empty_state_reason ? (
        <Card className="border-warning/40 bg-warning/5">
          <CardContent className="flex flex-col items-center justify-center gap-3 py-10 text-center">
            <AlertCircle className="h-6 w-6 text-warning" />
            <p className="text-sm font-medium">{analytics.empty_state_reason}</p>
            {hasActiveFilters && (
              <Button type="button" variant="outline" size="sm" onClick={clearAllFilters}>
                Clear Active Filters
              </Button>
            )}
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2 border-b border-border pb-2">
            <Button
              type="button"
              size="sm"
              variant={activeTab === "overview" ? "primary" : "ghost"}
              onClick={() => setActiveTab("overview")}
            >
              Overview &amp; KPIs
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "compare" ? "primary" : "ghost"}
              onClick={() => setActiveTab("compare")}
            >
              Period Comparisons &amp; Pareto
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "insights" ? "primary" : "ghost"}
              onClick={() => setActiveTab("insights")}
            >
              Smart Insights
            </Button>
          </div>

          {activeTab === "compare" && sessionId && effectiveTableId ? (
            <ComparisonsTab
              sessionId={sessionId}
              tableId={effectiveTableId}
              filters={filterSpec}
            />
          ) : activeTab === "insights" && sessionId && effectiveTableId ? (
            <InsightsTab
              sessionId={sessionId}
              tableId={effectiveTableId}
              filters={filterSpec}
            />
          ) : (
            <>
          {/* Adaptive KPI Cards */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {analytics.kpis.map((kpi) => (
              <Card key={kpi.kpi_id}>
                <CardHeader className="pb-2">
                  <div className="flex items-start justify-between gap-2">
                    <CardDescription className="text-xs font-medium">
                      {kpi.label}
                    </CardDescription>
                    <HowCalculatedPopover
                      title={kpi.label}
                      calculationDescription={kpi.calculation_description}
                      rowsUsed={kpi.rows_used}
                      totalRows={analytics.total_rows}
                      columnsUsed={kpi.columns_used}
                      requiredRoles={kpi.required_roles}
                      filtersApplied={analytics.meta.filters_applied}
                    />
                  </div>
                </CardHeader>
                <CardContent>
                  <p className="font-numeric text-2xl font-semibold tracking-tight">
                    {kpi.formatted_value}
                  </p>
                  <p className="mt-1.5 text-[11px] text-muted-foreground">
                    Requires: {kpi.required_roles.join(", ")}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>

          {/* Adaptive Charts */}
          {analytics.charts.length > 0 && (
            <div className="grid gap-5 lg:grid-cols-2">
              {analytics.charts.map((chart) => (
                <OverviewChartCard
                  key={chart.chart_id}
                  chart={chart}
                  totalRows={analytics.total_rows}
                  filtersApplied={analytics.meta.filters_applied}
                />
              ))}
            </div>
          )}

          {/* Missing-Role Notices */}
          {analytics.locked_features.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-medium text-muted-foreground">
                  Unavailable Analytics Modules (Missing Required Roles)
                </CardTitle>
              </CardHeader>
              <CardContent className="grid gap-3 md:grid-cols-2">
                {analytics.locked_features.map((lk) => (
                  <div
                    key={lk.feature_id}
                    className="flex items-start gap-2.5 rounded-lg border border-border bg-background/50 p-3 text-xs"
                  >
                    <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                    <div>
                      <p className="font-medium">{lk.label}</p>
                      <p className="mt-0.5 text-muted-foreground">{lk.reason}</p>
                      <p className="mt-1 text-[11px] text-primary">
                        Requires: {lk.required_roles.join(", ")}
                      </p>
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
            </>
          )}
        </>
      )}
    </div>
  );
}

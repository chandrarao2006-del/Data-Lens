"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Award,
  Database,
  FileUp,
  Loader2,
  Lock,
  TrendingUp,
} from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  getSessionTables,
  getTableProfile,
  runForecast,
  type ForecastFrequency,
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

const MEASURE_ROLES = new Set([
  "measure",
  "revenue",
  "cost",
  "profit",
  "price",
  "quantity",
  "discount",
  "rating",
  "duration",
  "target",
]);

export default function ForecastingPage() {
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

  const { data: profile } = useQuery({
    queryKey: ["table-profile", sessionId, effectiveTableId],
    queryFn: () => getTableProfile(sessionId!, effectiveTableId!),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  const dateColumns = React.useMemo(
    () =>
      (profile?.columns ?? []).filter(
        (c) => c.semantic_role === "date" || c.physical_type === "datetime"
      ),
    [profile]
  );
  const measureColumns = React.useMemo(
    () =>
      (profile?.columns ?? []).filter(
        (c) =>
          MEASURE_ROLES.has(c.semantic_role) ||
          (["integer", "float", "currency", "percentage"].includes(c.physical_type) &&
            !["entity_id", "transaction_id", "date"].includes(c.semantic_role))
      ),
    [profile]
  );

  const [dateCol, setDateCol] = React.useState<string>("");
  const [metricCol, setMetricCol] = React.useState<string>("");
  const [frequency, setFrequency] = React.useState<ForecastFrequency>("M");
  const [horizon, setHorizon] = React.useState<number>(6);

  React.useEffect(() => {
    setDateCol("");
    setMetricCol("");
  }, [effectiveTableId]);

  const { data: fcResp, isLoading: fcLoading } = useQuery({
    queryKey: [
      "forecast",
      sessionId,
      effectiveTableId,
      dateCol || null,
      metricCol || null,
      frequency,
      horizon,
    ],
    queryFn: () =>
      runForecast(sessionId!, effectiveTableId!, {
        date_column: dateCol || null,
        metric_column: metricCol || null,
        frequency,
        horizon,
      }),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  if (!sessionId || (!tablesLoading && tables.length === 0)) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-indigo-400" />
            Time-Series Forecasting
          </CardTitle>
          <CardDescription>
            Upload a dataset with date and numeric measure columns to benchmark forecasting models.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/app/upload">
            <Button type="button">
              <FileUp className="h-4 w-4" />
              Upload Dataset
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
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="primary">Rolling-Origin Evaluation</Badge>
            <Badge variant="warning">Estimates, not guarantees</Badge>
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight">Forecasting Studio</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Benchmarks Naive, Moving Average, Linear Trend, Holt-Winters ETS, and ARIMA strictly on chronological training splits with zero future leakage.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {tables.length > 0 && (
            <div className="flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-1.5">
              <Database className="h-4 w-4 text-muted-foreground" />
              <select
                aria-label="Select active table"
                value={effectiveTableId ?? ""}
                onChange={(e) => setActiveTableId(e.target.value)}
                className="bg-transparent text-sm font-medium focus:outline-none"
              >
                {tables.map((t) => (
                  <option key={t.table_id} value={t.table_id} className="bg-background">
                    {t.display_name} ({t.row_count.toLocaleString()} rows)
                  </option>
                ))}
              </select>
            </div>
          )}
          {fcResp && (
            <HowCalculatedPopover
              title="Forecasting Engine"
              calculationDescription={fcResp.meta.calculation_description}
              rowsUsed={fcResp.meta.rows_used}
              totalRows={fcResp.meta.total_rows}
              columnsUsed={fcResp.meta.columns_used}
              requiredRoles={fcResp.required_roles}
              filtersApplied={fcResp.meta.filters_applied}
            />
          )}
        </div>
      </div>

      {/* Controls */}
      <Card>
        <CardContent className="flex flex-wrap items-center gap-4 pt-4">
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Date Column</label>
            <select
              aria-label="Date Column"
              value={dateCol || fcResp?.date_column || ""}
              onChange={(e) => setDateCol(e.target.value)}
              className="block rounded-md border border-border bg-background px-2.5 py-1.5 text-sm"
            >
              {dateColumns.length === 0 ? (
                <option value="">None detected</option>
              ) : (
                dateColumns.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Measure Column</label>
            <select
              aria-label="Measure Column"
              value={metricCol || fcResp?.metric_column || ""}
              onChange={(e) => setMetricCol(e.target.value)}
              className="block rounded-md border border-border bg-background px-2.5 py-1.5 text-sm"
            >
              {measureColumns.length === 0 ? (
                <option value="">None detected</option>
              ) : (
                measureColumns.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Frequency</label>
            <select
              aria-label="Frequency"
              value={frequency}
              onChange={(e) => setFrequency(e.target.value as ForecastFrequency)}
              className="block rounded-md border border-border bg-background px-2.5 py-1.5 text-sm"
            >
              <option value="M">Monthly (min 6)</option>
              <option value="W">Weekly (min 8)</option>
              <option value="D">Daily (min 14)</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground">Horizon (Periods)</label>
            <select
              aria-label="Horizon"
              value={horizon}
              onChange={(e) => setHorizon(Number(e.target.value))}
              className="block rounded-md border border-border bg-background px-2.5 py-1.5 text-sm"
            >
              <option value={3}>3 periods</option>
              <option value={6}>6 periods</option>
              <option value={12}>12 periods</option>
            </select>
          </div>
        </CardContent>
      </Card>

      {fcLoading && (
        <Card>
          <CardContent className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
            Running rolling-origin validation and model tournament...
          </CardContent>
        </Card>
      )}

      {!fcLoading && fcResp && !fcResp.available && (
        <Card className="border-amber-500/30 bg-amber-500/5">
          <CardContent className="flex items-start gap-3 py-6">
            <Lock className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
            <div className="space-y-1 text-sm">
              <p className="font-semibold text-amber-300">Forecast Refused Safely</p>
              <p className="text-muted-foreground">{fcResp.unavailable_reason}</p>
              <p className="text-xs text-muted-foreground">
                Requires: {fcResp.required_roles.join(", ")}
              </p>
            </div>
          </CardContent>
        </Card>
      )}

      {!fcLoading && fcResp && fcResp.available && (
        <>
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div>
              <span className="font-semibold">{fcResp.disclaimer}</span>{" "}
              <span className="text-amber-200/80">{fcResp.leakage_check_note}</span>
            </div>
          </div>

          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">
                    {fcResp.metric_column} Forecast ({fcResp.frequency})
                  </CardTitle>
                  <CardDescription>
                    Champion model:{" "}
                    <span className="font-semibold text-foreground">{fcResp.champion_model}</span>{" "}
                    &middot; History: {fcResp.history_periods} periods &middot; Holdout start index:{" "}
                    {fcResp.eval_split_index}
                  </CardDescription>
                </div>
                <Badge variant="secondary">
                  <Award className="mr-1 h-3.5 w-3.5" />
                  {fcResp.champion_model}
                </Badge>
              </div>
            </CardHeader>
            <CardContent>
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={fcResp.series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" />
                    <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="actual"
                      name={`Actual (${fcResp.metric_column})`}
                      stroke="#38bdf8"
                      strokeWidth={2}
                      dot={{ r: 2.5 }}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="forecast"
                      name={`Forecast (${fcResp.champion_model})`}
                      stroke="#818cf8"
                      strokeWidth={2.5}
                      dot={{ r: 3 }}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="upper_95"
                      name="Upper 95%"
                      stroke="#94a3b8"
                      strokeDasharray="4 4"
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="lower_95"
                      name="Lower 95%"
                      stroke="#94a3b8"
                      strokeDasharray="4 4"
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Model Accuracy Leaderboard (Holdout Evaluation)</CardTitle>
              <CardDescription>
                Evaluated strictly out-of-sample on future holdout folds. Lowest RMSE selects champion.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-muted/50 text-muted-foreground">
                    <tr>
                      <th className="px-3 py-2 font-medium">Model</th>
                      <th className="px-3 py-2 font-medium">MAE</th>
                      <th className="px-3 py-2 font-medium">RMSE</th>
                      <th className="px-3 py-2 font-medium">sMAPE (%)</th>
                      <th className="px-3 py-2 font-medium">Safe MAPE (%)</th>
                      <th className="px-3 py-2 font-medium">Folds</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/60">
                    {fcResp.model_metrics.map((m) => (
                      <tr key={m.model_name} className={m.is_champion ? "bg-indigo-500/10" : ""}>
                        <td className="px-3 py-2 font-medium">
                          {m.model_name}{" "}
                          {m.is_champion && (
                            <Badge variant="primary" className="ml-1 text-[10px]">
                              Champion
                            </Badge>
                          )}
                        </td>
                        <td className="px-3 py-2">{m.mae.toLocaleString()}</td>
                        <td className="px-3 py-2">{m.rmse.toLocaleString()}</td>
                        <td className="px-3 py-2">{m.smape.toFixed(2)}%</td>
                        <td className="px-3 py-2">
                          {m.safe_mape !== null && m.safe_mape !== undefined
                            ? `${m.safe_mape.toFixed(2)}%`
                            : "N/A (zero actuals)"}
                        </td>
                        <td className="px-3 py-2">{m.folds_evaluated}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {fcResp.skipped_models.length > 0 && (
                <div className="space-y-1 rounded-lg border border-border/70 bg-muted/20 p-3 text-xs">
                  <p className="font-semibold text-muted-foreground">
                    Skipped Models (Minimum History / Suitability Checks)
                  </p>
                  {fcResp.skipped_models.map((sk) => (
                    <p key={sk.model_name} className="text-muted-foreground">
                      <span className="font-medium text-foreground">{sk.model_name}:</span> {sk.reason}
                    </p>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}

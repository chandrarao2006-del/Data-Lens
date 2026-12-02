"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Award,
  ChevronDown,
  ChevronUp,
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
import { DESIGN_TOKENS } from "@/lib/tokens";
import { useSessionStore } from "@/store/sessionStore";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { HelpTip } from "@/components/ui/HelpTip";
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
  const [showTech, setShowTech] = React.useState(false);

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
            <TrendingUp className="h-5 w-5 text-accent-text" />
            Future sales prediction
          </CardTitle>
          <CardDescription>
            Add a file with dates and numbers to see where things are heading.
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
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <Badge variant="warning">Estimates, not guarantees</Badge>
          </div>
          <h1 className="font-display text-2xl font-bold tracking-tight">
            Future sales prediction
          </h1>
          <p className="mt-1 text-base text-muted-foreground">
            Looks at past dates and numbers to guess what the next few months or weeks might look like.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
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
          {fcResp && (
            <HowCalculatedPopover
              title="How prediction works"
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

      <Card>
        <CardContent className="flex flex-wrap items-center gap-4 pt-5">
          <div className="space-y-1">
            <label className="text-xs font-semibold text-muted-foreground">Date column</label>
            <select
              aria-label="Date Column"
              value={dateCol || fcResp?.date_column || ""}
              onChange={(e) => setDateCol(e.target.value)}
              className="block rounded-lg border border-border bg-background px-2.5 py-1.5 text-sm"
            >
              {dateColumns.length === 0 ? (
                <option value="">No date column found</option>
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
            <label className="text-xs font-semibold text-muted-foreground">Number to predict</label>
            <select
              aria-label="Measure Column"
              value={metricCol || fcResp?.metric_column || ""}
              onChange={(e) => setMetricCol(e.target.value)}
              className="block rounded-lg border border-border bg-background px-2.5 py-1.5 text-sm"
            >
              {measureColumns.length === 0 ? (
                <option value="">No number column found</option>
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
            <label className="text-xs font-semibold text-muted-foreground">Time step</label>
            <select
              aria-label="Frequency"
              value={frequency}
              onChange={(e) => setFrequency(e.target.value as ForecastFrequency)}
              className="block rounded-lg border border-border bg-background px-2.5 py-1.5 text-sm"
            >
              <option value="M">Monthly (needs 6+ months)</option>
              <option value="W">Weekly (needs 8+ weeks)</option>
              <option value="D">Daily (needs 14+ days)</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className="text-xs font-semibold text-muted-foreground">How far ahead</label>
            <select
              aria-label="Horizon"
              value={horizon}
              onChange={(e) => setHorizon(Number(e.target.value))}
              className="block rounded-lg border border-border bg-background px-2.5 py-1.5 text-sm"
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
            <Loader2 className="h-4 w-4 animate-spin text-accent-text" />
            Checking past dates and building your prediction...
          </CardContent>
        </Card>
      )}

      {!fcLoading && fcResp && !fcResp.available && (
        <Card className="border-warning/40 bg-warning/10">
          <CardContent className="flex items-start gap-3 py-6">
            <Lock className="mt-0.5 h-5 w-5 shrink-0 text-warning" />
            <div className="space-y-1 text-sm">
              <p className="font-semibold">Not enough date history to predict yet</p>
              <p className="text-muted-foreground">{fcResp.unavailable_reason}</p>
            </div>
          </CardContent>
        </Card>
      )}

      {!fcLoading && fcResp && fcResp.available && (
        <>
          <div className="flex items-start gap-2.5 rounded-xl border border-warning/40 bg-warning/10 p-3.5 text-sm text-foreground">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
            <div className="space-y-1">
              <p className="font-semibold">
                {fcResp.trend_note ? fcResp.trend_note : "Estimates, not guarantees."}
              </p>
              <p className="text-xs text-muted-foreground">
                Future guesses assume past patterns keep going and do not account for sudden surprises.
              </p>
            </div>
          </div>

          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base">
                    Predicted {fcResp.metric_column}
                    <HelpTip text="The brown line shows your past numbers. The orange line shows our best guess for upcoming periods, with dashed lines for the likely high and low range." />
                  </CardTitle>
                  <CardDescription>
                    Checked across {fcResp.history_periods} past periods.
                  </CardDescription>
                </div>
                <Badge variant="primary">
                  <Award className="h-3.5 w-3.5" />
                  Best fit: {fcResp.champion_model}
                </Badge>
              </div>
            </CardHeader>
            <CardContent>
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={fcResp.series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis dataKey="period" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <Tooltip />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="actual"
                      name={`Past (${fcResp.metric_column})`}
                      stroke={DESIGN_TOKENS.chartPalette[1]}
                      strokeWidth={2.5}
                      dot={{ r: 2.5 }}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="forecast"
                      name="Predicted"
                      stroke={DESIGN_TOKENS.chartPalette[0]}
                      strokeWidth={2.8}
                      dot={{ r: 3 }}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="upper_95"
                      name="High estimate"
                      stroke={DESIGN_TOKENS.chartPalette[2]}
                      strokeDasharray="4 4"
                      dot={false}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="lower_95"
                      name="Low estimate"
                      stroke={DESIGN_TOKENS.chartPalette[2]}
                      strokeDasharray="4 4"
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </CardContent>
          </Card>

          {/* Technical details (error leaderboard & skipped models) hidden by default */}
          <Card>
            <button
              type="button"
              onClick={() => setShowTech((v) => !v)}
              className="flex w-full items-center justify-between p-5 text-left"
            >
              <span className="font-display text-sm font-bold text-foreground">
                Technical details (model accuracy scores)
              </span>
              {showTech ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
            {showTech && (
              <CardContent className="space-y-4 border-t border-border pt-4">
                <p className="text-xs text-muted-foreground">{fcResp.leakage_check_note}</p>
                <div className="overflow-x-auto rounded-xl border border-border">
                  <table className="font-tech w-full text-left text-xs">
                    <thead className="border-b border-border bg-muted/60 text-muted-foreground">
                      <tr>
                        <th className="px-3 py-2 font-medium">Method</th>
                        <th className="px-3 py-2 font-medium">MAE</th>
                        <th className="px-3 py-2 font-medium">RMSE</th>
                        <th className="px-3 py-2 font-medium">sMAPE (%)</th>
                        <th className="px-3 py-2 font-medium">Safe MAPE (%)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {fcResp.model_metrics.map((m) => (
                        <tr key={m.model_name} className={m.is_champion ? "bg-primary/10" : ""}>
                          <td className="px-3 py-2 font-semibold">
                            {m.model_name} {m.is_champion && "(Winner)"}
                          </td>
                          <td className="px-3 py-2">{m.mae.toLocaleString()}</td>
                          <td className="px-3 py-2">{m.rmse.toLocaleString()}</td>
                          <td className="px-3 py-2">{m.smape.toFixed(2)}%</td>
                          <td className="px-3 py-2">
                            {m.safe_mape !== null && m.safe_mape !== undefined
                              ? `${m.safe_mape.toFixed(2)}%`
                              : "N/A"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {fcResp.skipped_models.length > 0 && (
                  <div className="space-y-1 rounded-xl border border-border bg-background p-3 text-xs text-muted-foreground">
                    <p className="font-semibold text-foreground">Skipped methods:</p>
                    {fcResp.skipped_models.map((sk) => (
                      <p key={sk.model_name}>
                        <strong>{sk.model_name}:</strong> {sk.reason}
                      </p>
                    ))}
                  </div>
                )}
              </CardContent>
            )}
          </Card>
        </>
      )}
    </div>
  );
}

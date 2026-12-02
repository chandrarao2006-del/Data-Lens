"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3, Loader2 } from "lucide-react";
import {
  getCorrelations,
  queryExplorer,
  type AggregationType,
  type ColumnProfile,
  type ExplorerQueryResponse,
  type TimeGrainType,
} from "@/lib/api";
import { DESIGN_TOKENS } from "@/lib/tokens";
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
import { ChartExportControls } from "@/components/charts/ChartExportControls";

interface CustomChartTabProps {
  sessionId: string;
  tableId: string;
  tableName: string;
  columns: ColumnProfile[];
}

export function CustomChartTab({
  sessionId,
  tableId,
  tableName,
  columns,
}: CustomChartTabProps) {
  const numCols = columns.filter(
    (c) =>
      !c.is_empty &&
      ["integer", "float", "currency", "percentage"].includes(c.physical_type)
  );
  const dimCols = columns.filter(
    (c) =>
      !c.is_empty &&
      ["category", "geography", "boolean", "datetime", "text"].includes(c.physical_type)
  );

  const [chartType, setChartType] = React.useState<"bar" | "line" | "area" | "scatter">("bar");
  const [xCol, setXCol] = React.useState(dimCols[0]?.name ?? columns[0]?.name ?? "");
  const [yCol, setYCol] = React.useState(numCols[0]?.name ?? "");
  const [agg, setAgg] = React.useState<AggregationType>(numCols.length > 0 ? "sum" : "count");
  const [timeGrain, setTimeGrain] = React.useState<TimeGrainType | "">("");

  const [chartResult, setChartResult] = React.useState<ExplorerQueryResponse | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);
  const chartContainerRef = React.useRef<HTMLDivElement | null>(null);

  const { data: corrData } = useQuery({
    queryKey: ["explorer-correlations", sessionId, tableId],
    queryFn: () => getCorrelations(sessionId, tableId),
  });

  const xProfile = columns.find((c) => c.name === xCol);
  const isXDate = xProfile?.physical_type === "datetime" || xProfile?.semantic_role === "date";

  const buildChart = async () => {
    if (!xCol) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      if (chartType === "scatter") {
        const res = await queryExplorer(sessionId, tableId, {
          mode: "raw",
          page: 1,
          page_size: 200,
        });
        setChartResult(res);
      } else {
        const res = await queryExplorer(sessionId, tableId, {
          mode: "group_by",
          group_by: [xCol],
          metric_column: agg === "count" ? null : yCol || null,
          aggregation: agg,
          time_grain: isXDate && timeGrain ? timeGrain : null,
          limit: 50,
        });
        setChartResult(res);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to build custom chart.");
    } finally {
      setLoading(false);
    }
  };

  React.useEffect(() => {
    if (xCol) {
      void buildChart();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tableId]);

  const xKey = chartResult?.columns[0] ?? xCol;
  const yKey =
    chartType === "scatter"
      ? yCol
      : chartResult?.columns[chartResult.columns.length - 1] ?? yCol;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-primary" />
                Custom Chart Builder
              </CardTitle>
              <CardDescription>
                Choose chart type, X/Y columns, aggregation, and export PNG or CSV.
              </CardDescription>
            </div>
            {chartResult && (
              <div className="flex items-center gap-2">
                <HowCalculatedPopover
                  title="Custom Chart Query"
                  calculationDescription={chartResult.meta.calculation_description}
                  rowsUsed={chartResult.meta.rows_used}
                  totalRows={chartResult.meta.total_rows}
                  columnsUsed={chartResult.meta.columns_used}
                />
                <ChartExportControls
                  chartRef={chartContainerRef}
                  baseFilename={`${tableName}_${chartType}_chart`}
                  columns={chartResult.columns}
                  rows={chartResult.rows}
                />
              </div>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 md:grid-cols-5">
            <div>
              <label htmlFor="custom-chart-type" className="mb-1 block text-xs font-medium">
                Chart Type
              </label>
              <select
                id="custom-chart-type"
                value={chartType}
                onChange={(e) => setChartType(e.target.value as typeof chartType)}
                className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
              >
                <option value="bar">Bar</option>
                <option value="line">Line</option>
                <option value="area">Area</option>
                <option value="scatter">Scatter (Raw)</option>
              </select>
            </div>

            <div>
              <label htmlFor="custom-x-col" className="mb-1 block text-xs font-medium">
                X Axis Column
              </label>
              <select
                id="custom-x-col"
                value={xCol}
                onChange={(e) => setXCol(e.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
              >
                {columns.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="custom-agg" className="mb-1 block text-xs font-medium">
                Aggregation
              </label>
              <select
                id="custom-agg"
                disabled={chartType === "scatter"}
                value={agg}
                onChange={(e) => setAgg(e.target.value as AggregationType)}
                className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs disabled:opacity-50"
              >
                <option value="sum">SUM</option>
                <option value="avg">AVG</option>
                <option value="count">COUNT</option>
                <option value="count_distinct">COUNT DISTINCT</option>
                <option value="median">MEDIAN</option>
              </select>
            </div>

            <div>
              <label htmlFor="custom-y-col" className="mb-1 block text-xs font-medium">
                Y Axis Column
              </label>
              <select
                id="custom-y-col"
                disabled={chartType !== "scatter" && agg === "count"}
                value={yCol}
                onChange={(e) => setYCol(e.target.value)}
                className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs disabled:opacity-50"
              >
                {(numCols.length > 0 ? numCols : columns).map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-end gap-2">
              {isXDate && chartType !== "scatter" && (
                <select
                  aria-label="Time grain"
                  value={timeGrain}
                  onChange={(e) => setTimeGrain(e.target.value as TimeGrainType | "")}
                  className="h-9 rounded-lg border border-border bg-background px-2 text-xs"
                >
                  <option value="">Exact</option>
                  <option value="day">Day</option>
                  <option value="week">Week</option>
                  <option value="month">Month</option>
                  <option value="quarter">Quarter</option>
                  <option value="year">Year</option>
                </select>
              )}
              <Button type="button" size="sm" className="flex-1" disabled={loading} onClick={buildChart}>
                {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Render Chart"}
              </Button>
            </div>
          </div>

          {errorMsg && <p className="text-xs text-destructive">{errorMsg}</p>}

          {chartResult && chartResult.rows.length > 0 && (
            <div ref={chartContainerRef} className="h-80 w-full rounded-lg border border-border bg-background/40 p-3">
              <ResponsiveContainer width="100%" height="100%">
                {chartType === "line" ? (
                  <LineChart data={chartResult.rows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <Tooltip />
                    <Legend />
                    <Line type="monotone" dataKey={yKey} stroke={DESIGN_TOKENS.chartPalette[0]} strokeWidth={2.2} isAnimationActive={false} />
                  </LineChart>
                ) : chartType === "area" ? (
                  <AreaChart data={chartResult.rows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <Tooltip />
                    <Legend />
                    <Area
                      type="monotone"
                      dataKey={yKey}
                      stroke={DESIGN_TOKENS.chartPalette[0]}
                      fill={DESIGN_TOKENS.chartPalette[0]}
                      fillOpacity={0.22}
                      isAnimationActive={false}
                    />
                  </AreaChart>
                ) : chartType === "scatter" ? (
                  <ScatterChart>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis type="number" dataKey={xCol} name={xCol} tick={{ fontSize: 11 }} />
                    <YAxis type="number" dataKey={yCol} name={yCol} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Scatter name={`${xCol} vs ${yCol}`} data={chartResult.rows} fill={DESIGN_TOKENS.chartPalette[1]} />
                  </ScatterChart>
                ) : (
                  <BarChart data={chartResult.rows}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis dataKey={xKey} tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey={yKey} fill={DESIGN_TOKENS.chartPalette[0]} radius={[6, 6, 0, 0]} isAnimationActive={false} />
                  </BarChart>
                )}
              </ResponsiveContainer>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Correlations & Numeric Quartiles */}
      {corrData && corrData.numeric_columns.length >= 2 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">What moves together</CardTitle>
            <CardDescription>
              Numbers near 1.00 or -1.00 mean two number columns rise or fall together.
            </CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-muted/50">
                <tr>
                  <th className="px-3 py-2 font-medium">Column</th>
                  {corrData.numeric_columns.map((c) => (
                    <th key={c} className="px-3 py-2 font-medium">
                      {c}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {corrData.numeric_columns.map((rowCol) => (
                  <tr key={rowCol}>
                    <td className="px-3 py-2 font-medium">{rowCol}</td>
                    {corrData.numeric_columns.map((colCol) => {
                      const val = corrData.matrix[rowCol]?.[colCol];
                      return (
                        <td key={colCol} className="font-numeric px-3 py-2">
                          <Badge
                            variant={
                              val !== null && val !== undefined && Math.abs(val) >= 0.7 && rowCol !== colCol
                                ? "primary"
                                : "outline"
                            }
                            className="text-[11px]"
                          >
                            {val === null || val === undefined ? "—" : val.toFixed(2)}
                          </Badge>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

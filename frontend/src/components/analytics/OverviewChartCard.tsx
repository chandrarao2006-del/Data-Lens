"use client";

import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { OverviewChartData } from "@/lib/api";
import { DESIGN_TOKENS } from "@/lib/tokens";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { HowCalculatedPopover } from "@/components/analytics/HowCalculatedPopover";
import { ChartExportControls } from "@/components/charts/ChartExportControls";

function formatAxisTick(val: number, hint: string): string {
  if (hint === "percentage") return `${(val * 100).toFixed(0)}%`;
  if (Math.abs(val) >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M`;
  if (Math.abs(val) >= 1_000) return `${(val / 1_000).toFixed(1)}k`;
  return String(val);
}

interface OverviewChartCardProps {
  chart: OverviewChartData;
  totalRows: number;
  filtersApplied: Record<string, unknown>;
}

export function OverviewChartCard({
  chart,
  totalRows,
  filtersApplied,
}: OverviewChartCardProps) {
  const chartRef = React.useRef<HTMLDivElement | null>(null);

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="text-base">{chart.title}</CardTitle>
            <CardDescription className="text-xs">
              {chart.y_label} vs {chart.x_label}
            </CardDescription>
          </div>
          <div className="flex items-center gap-1.5">
            <ChartExportControls
              chartRef={chartRef}
              baseFilename={chart.chart_id}
              columns={[chart.x_key, chart.y_key]}
              rows={chart.data}
            />
            <HowCalculatedPopover
              title={chart.title}
              calculationDescription={chart.calculation_description}
              rowsUsed={chart.rows_used}
              totalRows={totalRows}
              columnsUsed={chart.columns_used}
              filtersApplied={filtersApplied}
            />
          </div>
        </div>
      </CardHeader>
      <CardContent>
        <div ref={chartRef} className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            {chart.chart_type === "line" ? (
              <LineChart data={chart.data} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis
                  dataKey={chart.x_key}
                  tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                />
                <YAxis
                  tickFormatter={(v: number) => formatAxisTick(v, chart.y_format_hint)}
                  tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "hsl(var(--popover))",
                    borderColor: "hsl(var(--border))",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Line
                  type="monotone"
                  dataKey={chart.y_key}
                  name={chart.y_label}
                  stroke={DESIGN_TOKENS.accents.primary}
                  strokeWidth={2.2}
                  dot={{ r: 3 }}
                />
              </LineChart>
            ) : (
              <BarChart data={chart.data} margin={{ top: 10, right: 16, left: 0, bottom: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis
                  dataKey={chart.x_key}
                  tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                />
                <YAxis
                  tickFormatter={(v: number) => formatAxisTick(v, chart.y_format_hint)}
                  tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "hsl(var(--popover))",
                    borderColor: "hsl(var(--border))",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <Legend wrapperStyle={{ fontSize: "12px" }} />
                <Bar
                  dataKey={chart.y_key}
                  name={chart.y_label}
                  fill={DESIGN_TOKENS.accents.secondary}
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      </CardContent>
    </Card>
  );
}

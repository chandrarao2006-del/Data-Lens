"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownRight, ArrowUpRight, Loader2, Lock } from "lucide-react";
import { comparePeriods, type GlobalFilterSpec, type TimeGrainType } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { HowCalculatedPopover } from "@/components/analytics/HowCalculatedPopover";

interface ComparisonsTabProps {
  sessionId: string;
  tableId: string;
  filters: GlobalFilterSpec;
}

export function ComparisonsTab({ sessionId, tableId, filters }: ComparisonsTabProps) {
  const [grain, setGrain] = React.useState<TimeGrainType>("month");

  const { data, isLoading } = useQuery({
    queryKey: ["period-compare", sessionId, tableId, grain, filters],
    queryFn: () => comparePeriods(sessionId, tableId, { grain, filters }),
  });

  if (isLoading || !data) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          Computing period comparisons, Pareto 80/20, and driver associations...
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Period-over-Period Comparison</CardTitle>
              <CardDescription>
                Uses your dataset&apos;s own latest period and preceding period.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <select
                aria-label="Comparison time grain"
                value={grain}
                onChange={(e) => setGrain(e.target.value as TimeGrainType)}
                className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs"
              >
                <option value="day">Daily</option>
                <option value="week">Weekly</option>
                <option value="month">Monthly</option>
                <option value="quarter">Quarterly</option>
                <option value="year">Yearly</option>
              </select>
              <HowCalculatedPopover
                title="Period Comparison Audit"
                calculationDescription={data.meta.calculation_description}
                rowsUsed={data.meta.rows_used}
                totalRows={data.meta.total_rows}
                columnsUsed={data.meta.columns_used}
                requiredRoles={data.required_roles}
                filtersApplied={data.meta.filters_applied}
              />
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {!data.available ? (
            <div className="flex items-start gap-2.5 rounded-lg border border-border bg-background/60 p-4 text-xs">
              <Lock className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
              <div>
                <p className="font-medium">{data.unavailable_reason}</p>
                <p className="mt-1 text-muted-foreground">
                  Requires: {data.required_roles.join(", ")}
                </p>
              </div>
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-4">
              <div className="rounded-lg border border-border bg-background/50 p-3.5">
                <p className="text-xs text-muted-foreground">
                  Previous ({data.previous_period})
                </p>
                <p className="font-numeric mt-1 text-xl font-semibold">
                  {data.previous_value?.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-background/50 p-3.5">
                <p className="text-xs text-muted-foreground">
                  Latest ({data.current_period})
                </p>
                <p className="font-numeric mt-1 text-xl font-semibold">
                  {data.current_value?.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-background/50 p-3.5">
                <p className="text-xs text-muted-foreground">
                  Difference ({data.metric_column})
                </p>
                <p className="font-numeric mt-1 flex items-center gap-1 text-xl font-semibold">
                  {(data.absolute_diff ?? 0) >= 0 ? (
                    <ArrowUpRight className="h-4 w-4 text-secondary" />
                  ) : (
                    <ArrowDownRight className="h-4 w-4 text-destructive" />
                  )}
                  {(data.absolute_diff ?? 0) >= 0 ? "+" : ""}
                  {data.absolute_diff?.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-background/50 p-3.5">
                <p className="text-xs text-muted-foreground">% Change</p>
                <p className="font-numeric mt-1 text-xl font-semibold">
                  {data.pct_change !== null && data.pct_change !== undefined
                    ? `${data.pct_change >= 0 ? "+" : ""}${data.pct_change.toFixed(2)}%`
                    : "Undefined"}
                </p>
                <p className="mt-1 text-[11px] text-muted-foreground">{data.pct_change_note}</p>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Pareto 80/20 */}
      {data.pareto_items.length > 0 && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-base">
                  Pareto 80/20 Concentration ({data.pareto_dimension})
                </CardTitle>
                <CardDescription>
                  {data.pareto_top_count} top segment(s) contribute{" "}
                  {data.pareto_top_share_pct.toFixed(1)}% of total.
                </CardDescription>
              </div>
              <Badge variant="secondary">80/20 Rule</Badge>
            </div>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-muted/50">
                <tr>
                  <th className="px-3 py-2 font-medium">{data.pareto_dimension}</th>
                  <th className="px-3 py-2 font-medium">Value</th>
                  <th className="px-3 py-2 font-medium">Share %</th>
                  <th className="px-3 py-2 font-medium">Cumulative %</th>
                  <th className="px-3 py-2 font-medium">Tier</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {data.pareto_items.slice(0, 12).map((item) => (
                  <tr key={item.label}>
                    <td className="px-3 py-2 font-medium">{item.label}</td>
                    <td className="font-numeric px-3 py-2">
                      {item.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    </td>
                    <td className="font-numeric px-3 py-2">{item.share_pct.toFixed(1)}%</td>
                    <td className="font-numeric px-3 py-2">{item.cumulative_pct.toFixed(1)}%</td>
                    <td className="px-3 py-2">
                      <Badge variant={item.in_top_80 ? "primary" : "outline"} className="text-[10px]">
                        {item.in_top_80 ? "Top 80%" : "Long tail"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      )}

      {/* Driver Associations */}
      {data.drivers.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Contributing Factor Associations</CardTitle>
            <CardDescription>
              Segment-level shifts associated with the period change (observational
              association, not causal proof).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {data.drivers.map((drv, idx) => (
              <div
                key={`${drv.dimension}-${drv.segment}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-background/50 px-3.5 py-2.5 text-xs"
              >
                <span>{drv.statement}</span>
                <Badge variant={drv.delta >= 0 ? "secondary" : "warning"} className="font-numeric">
                  {drv.delta >= 0 ? "+" : ""}
                  {drv.delta.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

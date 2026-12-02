"use client";

import * as React from "react";
import { useQuery } from "@tanstack/react-query";
import { Lightbulb, Loader2, Lock } from "lucide-react";
import { getSmartInsights, type GlobalFilterSpec } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { HowCalculatedPopover } from "@/components/analytics/HowCalculatedPopover";

interface InsightsTabProps {
  sessionId: string;
  tableId: string;
  filters: GlobalFilterSpec;
}

export function InsightsTab({ sessionId, tableId, filters }: InsightsTabProps) {
  const { data, isLoading } = useQuery({
    queryKey: ["smart-insights", sessionId, tableId, filters],
    queryFn: () => getSmartInsights(sessionId, tableId, filters),
  });

  if (isLoading || !data) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin text-accent-text" />
          Looking for helpful patterns in your data...
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Lightbulb className="h-4 w-4 text-accent-text" />
          <h2 className="font-display text-base font-bold">
            Key Findings ({data.insights.length})
          </h2>
        </div>
        <HowCalculatedPopover
          title="Smart Insights Engine"
          calculationDescription={data.meta.calculation_description}
          rowsUsed={data.meta.rows_used}
          totalRows={data.meta.total_rows}
          columnsUsed={data.meta.columns_used}
          filtersApplied={data.meta.filters_applied}
        />
      </div>

      {data.insights.length === 0 ? (
        <Card>
          <CardContent className="py-8 text-center text-sm text-muted-foreground">
            No statistical anomalies, missingness warnings, or role-gated insights
            triggered for the active slice.
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.insights.map((ins) => (
            <Card key={ins.insight_id}>
              <CardHeader className="pb-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge variant="outline" className="text-[10px] uppercase">
                    {ins.category}
                  </Badge>
                  <Badge
                    variant={ins.confidence === "high" ? "secondary" : "primary"}
                    className="text-[10px]"
                  >
                    {ins.confidence} confidence
                  </Badge>
                </div>
                <CardTitle className="mt-1.5 text-base leading-snug">
                  {ins.title}
                </CardTitle>
                <CardDescription className="text-xs">{ins.explanation}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                <div className="rounded-lg border border-border bg-background/50 p-2.5">
                  <p>
                    <strong className="text-foreground">Implication:</strong>{" "}
                    <span className="text-muted-foreground">{ins.business_implication}</span>
                  </p>
                  <p className="mt-1">
                    <strong className="text-foreground">Suggested action:</strong>{" "}
                    <span className="text-muted-foreground">{ins.suggested_action}</span>
                  </p>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  <strong>Evidence:</strong> {ins.evidence_note} · Requires:{" "}
                  {ins.required_roles.join(", ")}
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      {data.skipped_rules.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Skipped Insight Rules (Missing Required Roles)
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-2.5 md:grid-cols-2">
            {data.skipped_rules.map((sk) => (
              <div
                key={sk.rule_id}
                className="flex items-start gap-2 rounded-lg border border-border bg-background/40 p-3 text-xs"
              >
                <Lock className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                <div>
                  <p className="font-medium">{sk.label}</p>
                  <p className="text-muted-foreground">{sk.reason}</p>
                  <p className="mt-1 text-[11px] text-primary">
                    Requires: {sk.required_roles.join(", ")}
                  </p>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

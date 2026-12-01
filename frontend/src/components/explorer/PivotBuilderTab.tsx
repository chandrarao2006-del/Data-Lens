"use client";

import * as React from "react";
import { Download, Loader2, TableProperties } from "lucide-react";
import {
  exportQueryCsv,
  queryExplorer,
  type AggregationType,
  type ColumnProfile,
  type ExplorerQueryResponse,
} from "@/lib/api";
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

interface PivotBuilderTabProps {
  sessionId: string;
  tableId: string;
  tableName: string;
  columns: ColumnProfile[];
}

const AGG_OPTIONS: AggregationType[] = [
  "sum",
  "avg",
  "count",
  "count_distinct",
  "median",
  "min",
  "max",
];

export function PivotBuilderTab({
  sessionId,
  tableId,
  tableName,
  columns,
}: PivotBuilderTabProps) {
  const catCols = columns.filter(
    (c) =>
      !c.is_empty &&
      ["category", "geography", "boolean", "datetime", "text"].includes(c.physical_type)
  );
  const numCols = columns.filter(
    (c) =>
      !c.is_empty &&
      ["integer", "float", "currency", "percentage"].includes(c.physical_type)
  );

  const [rowDim, setRowDim] = React.useState(catCols[0]?.name ?? columns[0]?.name ?? "");
  const [pivotCol, setPivotCol] = React.useState<string>("");
  const [metricCol, setMetricCol] = React.useState(numCols[0]?.name ?? "");
  const [agg, setAgg] = React.useState<AggregationType>(numCols.length > 0 ? "sum" : "count");
  const [result, setResult] = React.useState<ExplorerQueryResponse | null>(null);
  const [loading, setLoading] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);

  const runPivotOrGroup = async () => {
    if (!rowDim) return;
    setLoading(true);
    setErrorMsg(null);
    try {
      const mode = pivotCol ? "pivot" : "group_by";
      const res = await queryExplorer(sessionId, tableId, {
        mode,
        group_by: [rowDim],
        pivot_column: pivotCol || null,
        metric_column: agg === "count" ? null : metricCol || null,
        aggregation: agg,
      });
      setResult(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to run pivot query.");
    } finally {
      setLoading(false);
    }
  };

  React.useEffect(() => {
    if (rowDim) {
      void runPivotOrGroup();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tableId]);

  const handleExport = async () => {
    if (!result) return;
    const mode = pivotCol ? "pivot" : "group_by";
    const csvText = await exportQueryCsv(
      sessionId,
      tableId,
      {
        mode,
        group_by: [rowDim],
        pivot_column: pivotCol || null,
        metric_column: agg === "count" ? null : metricCol || null,
        aggregation: agg,
      },
      false
    );
    const blob = new Blob([csvText], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${tableName}_${mode}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2">
              <TableProperties className="h-4 w-4 text-primary" />
              Group-By &amp; Pivot Table Builder
            </CardTitle>
            <CardDescription>
              Aggregate any dimension or cross-tabulate Row × Column dimensions in DuckDB.
            </CardDescription>
          </div>
          {result && (
            <div className="flex items-center gap-2">
              <HowCalculatedPopover
                title="Pivot / Group-By Query"
                calculationDescription={result.meta.calculation_description}
                rowsUsed={result.meta.rows_used}
                totalRows={result.meta.total_rows}
                columnsUsed={result.meta.columns_used}
              />
              <Button type="button" variant="outline" size="sm" onClick={handleExport}>
                <Download className="h-3.5 w-3.5" />
                Export CSV
              </Button>
            </div>
          )}
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 md:grid-cols-5">
          <div>
            <label htmlFor="pivot-row-dim" className="mb-1 block text-xs font-medium">
              Row Dimension
            </label>
            <select
              id="pivot-row-dim"
              value={rowDim}
              onChange={(e) => setRowDim(e.target.value)}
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
            <label htmlFor="pivot-col-dim" className="mb-1 block text-xs font-medium">
              Column Pivot (Optional)
            </label>
            <select
              id="pivot-col-dim"
              value={pivotCol}
              onChange={(e) => setPivotCol(e.target.value)}
              className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
            >
              <option value="">None (Group-By only)</option>
              {columns
                .filter((c) => c.name !== rowDim)
                .map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))}
            </select>
          </div>

          <div>
            <label htmlFor="pivot-agg" className="mb-1 block text-xs font-medium">
              Aggregation
            </label>
            <select
              id="pivot-agg"
              value={agg}
              onChange={(e) => setAgg(e.target.value as AggregationType)}
              className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
            >
              {AGG_OPTIONS.map((a) => (
                <option key={a} value={a}>
                  {a.toUpperCase()}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="pivot-metric" className="mb-1 block text-xs font-medium">
              Metric Column
            </label>
            <select
              id="pivot-metric"
              disabled={agg === "count"}
              value={metricCol}
              onChange={(e) => setMetricCol(e.target.value)}
              className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs disabled:opacity-50"
            >
              {columns.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-end">
            <Button type="button" className="w-full" size="sm" disabled={loading} onClick={runPivotOrGroup}>
              {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : "Run Pivot"}
            </Button>
          </div>
        </div>

        {errorMsg && <p className="text-xs text-destructive">{errorMsg}</p>}

        {result && (
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border bg-muted/50">
                <tr>
                  {result.columns.map((col) => (
                    <th key={col} className="whitespace-nowrap px-3 py-2.5 font-medium">
                      {col}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {result.rows.map((row, idx) => (
                  <tr key={idx} className="hover:bg-accent/30">
                    {result.columns.map((col) => {
                      const val = row[col];
                      return (
                        <td
                          key={col}
                          className="font-numeric whitespace-nowrap px-3 py-2 text-muted-foreground"
                        >
                          {typeof val === "number"
                            ? val.toLocaleString(undefined, { maximumFractionDigits: 2 })
                            : val === null || val === undefined
                              ? "—"
                              : String(val)}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {result && (
          <Badge variant="outline" className="font-numeric text-[11px]">
            {result.total_rows} output row(s)
          </Badge>
        )}
      </CardContent>
    </Card>
  );
}

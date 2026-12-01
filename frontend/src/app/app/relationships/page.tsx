"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeftRight,
  CheckCircle2,
  Database,
  FileUp,
  GitBranch,
  Loader2,
  ShieldCheck,
} from "lucide-react";
import {
  executeJoin,
  getRelationships,
  getSessionTables,
  type JoinExecuteResponse,
  type RelationshipCandidate,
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

export default function RelationshipsPage() {
  const queryClient = useQueryClient();
  const { sessionId, setActiveTableId } = useSessionStore();

  const { data: tablesResp } = useQuery({
    queryKey: ["session-tables", sessionId],
    queryFn: () => getSessionTables(sessionId!),
    enabled: Boolean(sessionId),
  });
  const tables = React.useMemo(() => tablesResp?.tables ?? [], [tablesResp]);

  const { data: relData, isLoading } = useQuery({
    queryKey: ["session-relationships", sessionId, tables.length],
    queryFn: () => getRelationships(sessionId!),
    enabled: Boolean(sessionId && tables.length >= 1),
  });

  const [leftTableId, setLeftTableId] = React.useState("");
  const [rightTableId, setRightTableId] = React.useState("");
  const [leftKey, setLeftKey] = React.useState("");
  const [rightKey, setRightKey] = React.useState("");
  const [joinType, setJoinType] = React.useState<"left" | "inner">("left");
  const [preAgg, setPreAgg] = React.useState(true);
  const [outputName, setOutputName] = React.useState("");
  const [isJoining, setIsJoining] = React.useState(false);
  const [joinError, setJoinError] = React.useState<string | null>(null);
  const [joinResult, setJoinResult] = React.useState<JoinExecuteResponse | null>(null);

  React.useEffect(() => {
    if (!relData) return;
    if (relData.relationships.length > 0 && !leftTableId) {
      const top = relData.relationships[0];
      setLeftTableId(top.left_table_id);
      setRightTableId(top.right_table_id);
      setLeftKey(top.left_key);
      setRightKey(top.right_key);
      setPreAgg(top.recommended_pre_aggregate);
    } else if (tables.length >= 2 && !leftTableId) {
      setLeftTableId(tables[0].table_id);
      setRightTableId(tables[1].table_id);
      setLeftKey(tables[0].columns[0]?.name ?? "");
      setRightKey(tables[1].columns[0]?.name ?? "");
    }
  }, [relData, tables, leftTableId]);

  const selectCandidate = (cand: RelationshipCandidate) => {
    setLeftTableId(cand.left_table_id);
    setRightTableId(cand.right_table_id);
    setLeftKey(cand.left_key);
    setRightKey(cand.right_key);
    setPreAgg(cand.recommended_pre_aggregate);
    setJoinResult(null);
    setJoinError(null);
  };

  const handleExecuteJoin = async () => {
    if (!sessionId || !leftTableId || !rightTableId || !leftKey || !rightKey) return;
    setIsJoining(true);
    setJoinError(null);
    try {
      const res = await executeJoin(sessionId, {
        left_table_id: leftTableId,
        right_table_id: rightTableId,
        left_key: leftKey,
        right_key: rightKey,
        join_type: joinType,
        pre_aggregate_many: preAgg,
        output_table_name: outputName.trim() || undefined,
      });
      setJoinResult(res);
      setActiveTableId(res.joined_table.table_id);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["session-tables", sessionId] }),
        queryClient.invalidateQueries({ queryKey: ["session-relationships", sessionId] }),
      ]);
    } catch (err) {
      setJoinError(err instanceof Error ? err.message : "Join execution failed.");
    } finally {
      setIsJoining(false);
    }
  };

  const leftCols = tables.find((t) => t.table_id === leftTableId)?.columns ?? [];
  const rightCols = tables.find((t) => t.table_id === rightTableId)?.columns ?? [];

  if (tables.length < 2) {
    return (
      <div className="mx-auto max-w-4xl space-y-6">
        <Badge variant="outline">Relational Engine</Badge>
        <h1 className="text-2xl font-semibold tracking-tight">Multi-Table Relationships</h1>
        <Card className="border-dashed">
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/15 text-primary">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>Upload 2 or more tables to detect relationships</CardTitle>
                <CardDescription>
                  Requires at least 2 tables in the active session (for example, orders +
                  payments or employees + departments).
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
              Upload Additional Table
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <Badge variant="outline" className="mb-2">
          Exact DuckDB Relational Engine
        </Badge>
        <h1 className="text-2xl font-semibold tracking-tight">
          Multi-Table Relationships &amp; Safe Joins
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Every candidate key, grain, and cardinality (1:1 / 1:N / N:M) is confirmed with
          exact DuckDB queries before joining, with post-join measure conservation checks.
        </p>
      </div>

      {isLoading || !relData ? (
        <Card>
          <CardContent className="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Running exact DuckDB key &amp; grain checks...
          </CardContent>
        </Card>
      ) : (
        <>
          {/* Grain Overview Diagram Cards */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <GitBranch className="h-4 w-4 text-primary" />
                Detected Table Grains &amp; Confirmed Key Relationships
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="grid gap-3 md:grid-cols-3">
                {relData.tables.map((tbl) => (
                  <div
                    key={tbl.table_id}
                    className="rounded-lg border border-border bg-background/60 p-3.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm">{tbl.display_name}</span>
                      <Badge variant="outline" className="font-numeric">
                        {tbl.row_count.toLocaleString()} rows
                      </Badge>
                    </div>
                    <p className="mt-1.5 text-muted-foreground">{tbl.grain_description}</p>
                    {tbl.unique_key_candidates.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {tbl.unique_key_candidates.map((k) => (
                          <Badge key={k} variant="secondary" className="font-mono text-[10px]">
                            PK: {k}
                          </Badge>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {relData.relationships.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No automatic key overlaps met the threshold—you can still configure a
                  manual join below.
                </p>
              ) : (
                <div className="space-y-2">
                  {relData.relationships.map((rel) => (
                    <button
                      key={rel.relationship_id}
                      type="button"
                      onClick={() => selectCandidate(rel)}
                      className="flex w-full flex-col justify-between gap-2 rounded-lg border border-border bg-card/70 p-3.5 text-left hover:border-primary/50 transition-colors sm:flex-row sm:items-center"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2 text-sm font-medium">
                          <span>{rel.left_table_name}</span>
                          <code className="font-mono rounded bg-muted px-1.5 py-0.5 text-xs">
                            {rel.left_key}
                          </code>
                          <ArrowLeftRight className="h-3.5 w-3.5 text-primary" />
                          <span>{rel.right_table_name}</span>
                          <code className="font-mono rounded bg-muted px-1.5 py-0.5 text-xs">
                            {rel.right_key}
                          </code>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          {rel.pre_aggregate_reason}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-2">
                        <Badge variant={rel.cardinality === "1:1" ? "secondary" : "warning"}>
                          {rel.cardinality}
                        </Badge>
                        <Badge variant="outline" className="font-numeric text-[11px]">
                          {rel.exact_overlap_keys} overlap ({Math.round(rel.overlap_ratio * 100)}%)
                        </Badge>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Confirmed Join Builder */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Confirm Join Plan</CardTitle>
              <CardDescription>
                Pre-aggregating the many-side aggregates child metrics to the parent key
                grain before joining so parent totals never duplicate.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 md:grid-cols-4">
                <div>
                  <label className="mb-1 block text-xs font-medium">Left (Primary) Table</label>
                  <select
                    aria-label="Left table"
                    value={leftTableId}
                    onChange={(e) => setLeftTableId(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
                  >
                    {tables.map((t) => (
                      <option key={t.table_id} value={t.table_id}>
                        {t.display_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Left Join Key</label>
                  <select
                    aria-label="Left join key"
                    value={leftKey}
                    onChange={(e) => setLeftKey(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
                  >
                    {leftCols.map((c) => (
                      <option key={c.name} value={c.name}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Right Table</label>
                  <select
                    aria-label="Right table"
                    value={rightTableId}
                    onChange={(e) => setRightTableId(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
                  >
                    {tables.map((t) => (
                      <option key={t.table_id} value={t.table_id}>
                        {t.display_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium">Right Join Key</label>
                  <select
                    aria-label="Right join key"
                    value={rightKey}
                    onChange={(e) => setRightKey(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border bg-background px-2.5 text-xs"
                  >
                    {rightCols.map((c) => (
                      <option key={c.name} value={c.name}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-4 text-xs">
                <label className="flex items-center gap-2">
                  <span>Join Type:</span>
                  <select
                    aria-label="Join type"
                    value={joinType}
                    onChange={(e) => setJoinType(e.target.value as "left" | "inner")}
                    className="h-8 rounded border border-border bg-background px-2"
                  >
                    <option value="left">LEFT JOIN (keep all left rows)</option>
                    <option value="inner">INNER JOIN (matched keys only)</option>
                  </select>
                </label>

                <label className="flex cursor-pointer items-center gap-2">
                  <input
                    type="checkbox"
                    checked={preAgg}
                    onChange={(e) => setPreAgg(e.target.checked)}
                  />
                  <span>Pre-aggregate many-side to prevent measure inflation</span>
                </label>

                <input
                  type="text"
                  placeholder="Optional joined table name..."
                  value={outputName}
                  onChange={(e) => setOutputName(e.target.value)}
                  className="h-8 rounded border border-border bg-background px-2.5"
                />
              </div>

              <div className="flex justify-end">
                <Button type="button" disabled={isJoining} onClick={handleExecuteJoin}>
                  {isJoining ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Executing Join &amp; Audit...
                    </>
                  ) : (
                    "Execute Confirmed Join"
                  )}
                </Button>
              </div>

              {joinError && (
                <p role="alert" className="text-xs text-destructive">
                  {joinError}
                </p>
              )}
            </CardContent>
          </Card>

          {/* Post-Join Measure Conservation Audit */}
          {joinResult && (
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-secondary" />
                    <CardTitle className="text-base">
                      Joined Table Created: {joinResult.joined_table.display_name}
                    </CardTitle>
                  </div>
                  <Badge variant={joinResult.audit_passed ? "secondary" : "warning"}>
                    {joinResult.audit_passed ? (
                      <>
                        <CheckCircle2 className="h-3 w-3" />
                        Measure Totals Conserved
                      </>
                    ) : (
                      <>
                        <AlertTriangle className="h-3 w-3" />
                        Inflation Warning
                      </>
                    )}
                  </Badge>
                </div>
                <CardDescription>
                  {joinResult.meta.calculation_description}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {joinResult.warnings.map((w) => (
                  <p key={w} className="text-xs text-warning">
                    {w}
                  </p>
                ))}
                {joinResult.measure_audit.length > 0 && (
                  <div className="overflow-x-auto rounded-lg border border-border">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-border bg-muted/50">
                        <tr>
                          <th className="px-3 py-2 font-medium">Measure Column</th>
                          <th className="px-3 py-2 font-medium">Sum Before Join</th>
                          <th className="px-3 py-2 font-medium">Sum After Join</th>
                          <th className="px-3 py-2 font-medium">Difference</th>
                          <th className="px-3 py-2 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {joinResult.measure_audit.map((m) => (
                          <tr key={m.column}>
                            <td className="px-3 py-2 font-medium">{m.column}</td>
                            <td className="font-numeric px-3 py-2">{m.sum_before.toLocaleString()}</td>
                            <td className="font-numeric px-3 py-2">{m.sum_after.toLocaleString()}</td>
                            <td className="font-numeric px-3 py-2">{m.difference}</td>
                            <td className="px-3 py-2">
                              <Badge variant={m.conserved ? "secondary" : "destructive"}>
                                {m.conserved ? "Conserved" : "Mismatch"}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}

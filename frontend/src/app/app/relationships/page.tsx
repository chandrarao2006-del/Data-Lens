"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowLeftRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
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
import { HelpTip } from "@/components/ui/HelpTip";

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
    enabled: Boolean(sessionId && tables.length >= 2),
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
  const [showTech, setShowTech] = React.useState(false);

  React.useEffect(() => {
    if (tables.length < 2) return;
    if (relData && relData.relationships.length > 0 && !leftTableId) {
      const top = relData.relationships[0];
      if (top.left_table_id !== top.right_table_id) {
        setLeftTableId(top.left_table_id);
        setRightTableId(top.right_table_id);
        setLeftKey(top.left_key);
        setRightKey(top.right_key);
        setPreAgg(top.recommended_pre_aggregate);
        return;
      }
    }
    if (!leftTableId || !rightTableId || leftTableId === rightTableId) {
      const first = tables[0];
      const second = tables.find((t) => t.table_id !== first.table_id) ?? tables[1];
      setLeftTableId(first.table_id);
      setRightTableId(second.table_id);
      setLeftKey(first.columns[0]?.name ?? "");
      setRightKey(second.columns[0]?.name ?? "");
    }
  }, [relData, tables, leftTableId, rightTableId]);

  const handleLeftTableChange = (nextLeftId: string) => {
    setLeftTableId(nextLeftId);
    const leftT = tables.find((t) => t.table_id === nextLeftId);
    setLeftKey(leftT?.columns[0]?.name ?? "");
    if (rightTableId === nextLeftId) {
      const alt = tables.find((t) => t.table_id !== nextLeftId);
      if (alt) {
        setRightTableId(alt.table_id);
        setRightKey(alt.columns[0]?.name ?? "");
      }
    }
  };

  const handleRightTableChange = (nextRightId: string) => {
    setRightTableId(nextRightId);
    const rightT = tables.find((t) => t.table_id === nextRightId);
    setRightKey(rightT?.columns[0]?.name ?? "");
  };

  const selectCandidate = (cand: RelationshipCandidate) => {
    if (cand.left_table_id === cand.right_table_id) return;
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
    if (leftTableId === rightTableId) {
      setJoinError("Pick two different tables so we can connect them.");
      return;
    }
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
      setJoinError(
        err instanceof Error ? err.message : "Could not combine those two tables."
      );
    } finally {
      setIsJoining(false);
    }
  };

  const leftCols = tables.find((t) => t.table_id === leftTableId)?.columns ?? [];
  const rightTableOptions = tables.filter((t) => t.table_id !== leftTableId);
  const rightCols = tables.find((t) => t.table_id === rightTableId)?.columns ?? [];

  if (tables.length < 2) {
    return (
      <div className="mx-auto max-w-4xl space-y-6">
        <div>
          <h1 className="font-display text-2xl font-bold tracking-tight">Connect Tables</h1>
          <p className="mt-1 text-base text-muted-foreground">
            Link two files together using matching columns like order ID or customer ID.
          </p>
        </div>

        <Card className="border-dashed">
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary/15 text-accent-text">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>Add a second table to see how tables connect.</CardTitle>
                <CardDescription>
                  Upload one more file (or try the Olist multi-file sample) so we can link them together.
                </CardDescription>
              </div>
            </div>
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
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold tracking-tight">Connect Tables</h1>
        <p className="mt-1 text-base text-muted-foreground">
          Link matching columns across your files while keeping your totals accurate.
        </p>
      </div>

      {isLoading || !relData ? (
        <Card>
          <CardContent className="flex items-center justify-center gap-2 py-10 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-accent-text" />
            Checking how your tables line up...
          </CardContent>
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <GitBranch className="h-4 w-4 text-accent-text" />
                Matching Connections Found
                <HelpTip text="When two tables share an ID column, you can click a match below to combine them safely." />
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 md:grid-cols-3">
                {relData.tables.map((tbl) => (
                  <div
                    key={tbl.table_id}
                    className="rounded-xl border border-border bg-background p-3.5 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-display text-sm font-bold">{tbl.display_name}</span>
                      <Badge variant="outline">{tbl.row_count.toLocaleString()} rows</Badge>
                    </div>
                    <p className="mt-1.5 text-muted-foreground">{tbl.grain_description}</p>
                  </div>
                ))}
              </div>

              {relData.relationships.filter((r) => r.left_table_id !== r.right_table_id).length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  We did not find an automatic match. Pick the two tables and columns you want to connect below.
                </p>
              ) : (
                <div className="space-y-2">
                  {relData.relationships
                    .filter((rel) => rel.left_table_id !== rel.right_table_id)
                    .map((rel) => (
                      <button
                        key={rel.relationship_id}
                        type="button"
                        onClick={() => selectCandidate(rel)}
                        className="flex w-full flex-col justify-between gap-2 rounded-xl border border-border bg-background p-3.5 text-left hover:border-primary transition-colors sm:flex-row sm:items-center"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2 text-sm font-semibold">
                            <span>{rel.left_table_name}</span>
                            <code className="rounded bg-card px-1.5 py-0.5 text-xs text-accent-text">
                              {rel.left_key}
                            </code>
                            <ArrowLeftRight className="h-3.5 w-3.5 text-accent-text" />
                            <span>{rel.right_table_name}</span>
                            <code className="rounded bg-card px-1.5 py-0.5 text-xs text-accent-text">
                              {rel.right_key}
                            </code>
                          </div>
                          <p className="text-xs text-muted-foreground">
                            {Math.round(rel.overlap_ratio * 100)}% of values match ({rel.exact_overlap_keys} keys)
                          </p>
                        </div>
                        <Badge variant="outline">Click to select</Badge>
                      </button>
                    ))}
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Combine Two Tables</CardTitle>
              <CardDescription>
                Choose your main table on the left and the extra details table on the right.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 md:grid-cols-4">
                <div>
                  <label className="mb-1 block text-xs font-semibold">First Table</label>
                  <select
                    aria-label="Left table"
                    value={leftTableId}
                    onChange={(e) => handleLeftTableChange(e.target.value)}
                    className="h-10 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                  >
                    {tables.map((t) => (
                      <option key={t.table_id} value={t.table_id}>
                        {t.display_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">Matching Column</label>
                  <select
                    aria-label="Left join key"
                    value={leftKey}
                    onChange={(e) => setLeftKey(e.target.value)}
                    className="h-10 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                  >
                    {leftCols.map((c) => (
                      <option key={c.name} value={c.name}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">Second Table</label>
                  <select
                    aria-label="Right table"
                    value={rightTableId}
                    onChange={(e) => handleRightTableChange(e.target.value)}
                    className="h-10 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                  >
                    {rightTableOptions.map((t) => (
                      <option key={t.table_id} value={t.table_id}>
                        {t.display_name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold">Matching Column</label>
                  <select
                    aria-label="Right join key"
                    value={rightKey}
                    onChange={(e) => setRightKey(e.target.value)}
                    className="h-10 w-full rounded-lg border border-border bg-background px-2.5 text-sm"
                  >
                    {rightCols.map((c) => (
                      <option key={c.name} value={c.name}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-4 text-sm">
                <label className="flex items-center gap-2">
                  <span>Keep rows:</span>
                  <select
                    aria-label="Join type"
                    value={joinType}
                    onChange={(e) => setJoinType(e.target.value as "left" | "inner")}
                    className="h-9 rounded-lg border border-border bg-background px-2 text-xs"
                  >
                    <option value="left">All rows from first table</option>
                    <option value="inner">Only matching rows</option>
                  </select>
                </label>

                <label className="flex cursor-pointer items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={preAgg}
                    onChange={(e) => setPreAgg(e.target.checked)}
                    className="h-4 w-4 accent-[#E8742A]"
                  />
                  <span>Group extra rows first so totals do not double-count (Recommended)</span>
                </label>

                <input
                  type="text"
                  placeholder="Name for combined table (optional)"
                  value={outputName}
                  onChange={(e) => setOutputName(e.target.value)}
                  className="h-9 rounded-lg border border-border bg-background px-3 text-xs"
                />
              </div>

              <div className="flex justify-end">
                <Button type="button" disabled={isJoining} onClick={handleExecuteJoin}>
                  {isJoining ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Combining Tables...
                    </>
                  ) : (
                    "Combine Tables"
                  )}
                </Button>
              </div>

              {joinError && (
                <p role="alert" className="text-sm font-semibold text-destructive">
                  {joinError}
                </p>
              )}
            </CardContent>
          </Card>

          {joinResult && (
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-success" />
                    <CardTitle className="text-base">
                      Created Combined Table: {joinResult.joined_table.display_name}
                    </CardTitle>
                  </div>
                  <Badge variant={joinResult.audit_passed ? "success" : "warning"}>
                    {joinResult.audit_passed ? (
                      <>
                        <CheckCircle2 className="h-3 w-3" />
                        Totals Stayed Accurate
                      </>
                    ) : (
                      <>
                        <AlertTriangle className="h-3 w-3" />
                        Totals Changed After Combining
                      </>
                    )}
                  </Badge>
                </div>
                <CardDescription>
                  Combined table has {joinResult.joined_table.row_count.toLocaleString()} rows.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <button
                  type="button"
                  onClick={() => setShowTech((v) => !v)}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent-text hover:underline"
                >
                  {showTech ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                  Technical details (join check)
                </button>
                {showTech && (
                  <div className="font-tech rounded-xl border border-border bg-background p-3 text-xs text-muted-foreground">
                    {joinResult.meta.calculation_description}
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

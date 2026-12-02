"use client";

import * as React from "react";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BrainCircuit,
  ChevronDown,
  ChevronUp,
  Database,
  FileUp,
  Loader2,
  Lock,
  Users,
} from "lucide-react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import {
  getEntityOverview,
  getSessionTables,
  getTableProfile,
  runClustering,
  runSupervisedBaseline,
  type SupervisedResponse,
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

export default function EntitiesPage() {
  const { sessionId, activeTableId, setActiveTableId } = useSessionStore();
  const [activeTab, setActiveTab] = React.useState<"cohorts" | "ml">("cohorts");
  const [showTech, setShowTech] = React.useState(false);
  const [targetCol, setTargetCol] = React.useState<string>("");
  const [supResult, setSupResult] = React.useState<SupervisedResponse | null>(null);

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

  const { data: entResp, isLoading: entLoading } = useQuery({
    queryKey: ["entity-overview", sessionId, effectiveTableId],
    queryFn: () => getEntityOverview(sessionId!, effectiveTableId!),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  const { data: clResp, isLoading: clLoading } = useQuery({
    queryKey: ["ml-cluster", sessionId, effectiveTableId],
    queryFn: () => runClustering(sessionId!, effectiveTableId!),
    enabled: Boolean(sessionId && effectiveTableId && activeTab === "ml"),
  });

  React.useEffect(() => {
    setTargetCol("");
    setSupResult(null);
  }, [effectiveTableId]);

  const eligibleTargets = React.useMemo(
    () =>
      (profile?.columns ?? []).filter(
        (c) =>
          !["empty", "datetime"].includes(c.physical_type) &&
          !["entity_id", "transaction_id", "date"].includes(c.semantic_role)
      ),
    [profile]
  );

  React.useEffect(() => {
    if (!targetCol && eligibleTargets.length > 0) {
      setTargetCol(eligibleTargets[0].name);
    }
  }, [eligibleTargets, targetCol]);

  const supMut = useMutation({
    mutationFn: () =>
      runSupervisedBaseline(sessionId!, effectiveTableId!, {
        target_column: targetCol,
      }),
    onSuccess: (res) => setSupResult(res),
  });

  const cohortMatrix = React.useMemo(() => {
    const map = new Map<string, Map<number, { rate: number; size: number }>>();
    for (const cell of entResp?.cohort_cells ?? []) {
      if (!map.has(cell.cohort)) map.set(cell.cohort, new Map());
      map.get(cell.cohort)!.set(cell.period_offset, {
        rate: cell.retention_rate,
        size: cell.cohort_size,
      });
    }
    return Array.from(map.entries()).slice(-10);
  }, [entResp]);

  if (!sessionId || (!tablesLoading && tables.length === 0)) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Users className="h-5 w-5 text-accent-text" />
            Your customers
          </CardTitle>
          <CardDescription>
            Add a file with customer or person IDs to see who comes back and which groups spend the most.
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
          <h1 className="font-display text-2xl font-bold tracking-tight">Your customers</h1>
          <p className="mt-1 text-base text-muted-foreground">
            See how many people return, which customer groups buy most often, and similar customer clusters.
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
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant={activeTab === "cohorts" ? "primary" : "outline"}
          size="sm"
          onClick={() => setActiveTab("cohorts")}
        >
          <Users className="h-4 w-4" />
          Customer Groups &amp; Return Visits
        </Button>
        <Button
          type="button"
          variant={activeTab === "ml" ? "primary" : "outline"}
          size="sm"
          onClick={() => setActiveTab("ml")}
        >
          <BrainCircuit className="h-4 w-4" />
          Similar Groups (Advanced)
        </Button>
      </div>

      {activeTab === "cohorts" && (
        <>
          {entLoading && (
            <Card>
              <CardContent className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin text-accent-text" />
                Checking customer visits and spending...
              </CardContent>
            </Card>
          )}

          {!entLoading && entResp && !entResp.available && (
            <Card className="border-warning/40 bg-warning/10">
              <CardContent className="flex items-start gap-3 py-6 text-sm">
                <Lock className="mt-0.5 h-5 w-5 shrink-0 text-warning" />
                <div>
                  <p className="font-semibold">Needs an ID column first</p>
                  <p className="mt-1 text-muted-foreground">
                    We did not find a customer or person ID column in this file.
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {!entLoading && entResp && entResp.available && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-muted-foreground">
                  Grouped by <strong className="text-foreground">{entResp.entity_column}</strong>
                  {entResp.reference_max_date && (
                    <> &middot; Latest date in file: <strong className="text-foreground">{entResp.reference_max_date}</strong></>
                  )}
                </p>
                <HowCalculatedPopover
                  title="How customer groups were calculated"
                  calculationDescription={entResp.meta.calculation_description}
                  rowsUsed={entResp.meta.rows_used}
                  totalRows={entResp.meta.total_rows}
                  columnsUsed={entResp.meta.columns_used}
                  filtersApplied={entResp.meta.filters_applied}
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-3">
                <Card>
                  <CardHeader className="pb-2">
                    <CardDescription>Total People / IDs</CardDescription>
                    <CardTitle className="font-display text-2xl font-bold">
                      {entResp.total_entities.toLocaleString()}
                    </CardTitle>
                  </CardHeader>
                </Card>
                <Card>
                  <CardHeader className="pb-2">
                    <CardDescription>Came Back 2+ Times</CardDescription>
                    <CardTitle className="font-display text-2xl font-bold">
                      {entResp.repeat_entities.toLocaleString()}
                    </CardTitle>
                  </CardHeader>
                </Card>
                <Card>
                  <CardHeader className="pb-2">
                    <CardDescription>Return Rate</CardDescription>
                    <CardTitle className="font-display text-2xl font-bold text-accent-text">
                      {(entResp.repeat_rate * 100).toFixed(1)}%
                    </CardTitle>
                  </CardHeader>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    Customer Groups
                    <HelpTip text="Groups people by how recently they bought, how often they come back, and how much they spent." />
                  </CardTitle>
                  <CardDescription>
                    Measured from {entResp.reference_max_date ?? "the newest date"} using{" "}
                    {entResp.metric_column ?? "visit count"}.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {!entResp.rfm_available ? (
                    <p className="text-sm text-muted-foreground">{entResp.rfm_unavailable_reason}</p>
                  ) : (
                    <div className="overflow-x-auto rounded-xl border border-border">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-border bg-muted/60 text-muted-foreground">
                          <tr>
                            <th className="px-3 py-2 font-semibold">Group</th>
                            <th className="px-3 py-2 font-semibold">People</th>
                            <th className="px-3 py-2 font-semibold">Share</th>
                            <th className="px-3 py-2 font-semibold">Avg Days Since Last Visit</th>
                            <th className="px-3 py-2 font-semibold">Avg Visits</th>
                            <th className="px-3 py-2 font-semibold">Avg Total ({entResp.metric_column})</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {entResp.rfm_segments.map((seg) => (
                            <tr key={seg.segment}>
                              <td className="px-3 py-2 font-semibold">{seg.segment}</td>
                              <td className="px-3 py-2">{seg.entity_count.toLocaleString()}</td>
                              <td className="px-3 py-2">{seg.share_pct.toFixed(1)}%</td>
                              <td className="px-3 py-2">{seg.avg_recency_days.toFixed(1)}</td>
                              <td className="px-3 py-2">{seg.avg_frequency.toFixed(2)}</td>
                              <td className="px-3 py-2">{seg.avg_monetary.toLocaleString()}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    Monthly Return Visits
                    <HelpTip text="Shows what share of people who started in a given month came back in later months." />
                  </CardTitle>
                  <CardDescription>
                    Share of first-month customers who returned 1 to 5 months later.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {!entResp.cohort_available ? (
                    <p className="text-sm text-muted-foreground">{entResp.cohort_unavailable_reason}</p>
                  ) : (
                    <div className="overflow-x-auto rounded-xl border border-border">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-border bg-muted/60 text-muted-foreground">
                          <tr>
                            <th className="px-3 py-2 font-semibold">Starting Month</th>
                            {[0, 1, 2, 3, 4, 5].map((off) => (
                              <th key={off} className="px-3 py-2 font-semibold">
                                Month +{off}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {cohortMatrix.map(([cohortName, offsets]) => (
                            <tr key={cohortName}>
                              <td className="px-3 py-2 font-semibold">{cohortName}</td>
                              {[0, 1, 2, 3, 4, 5].map((off) => {
                                const cell = offsets.get(off);
                                return (
                                  <td key={off} className="px-3 py-2">
                                    {cell ? `${(cell.rate * 100).toFixed(0)}%` : "—"}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          )}
        </>
      )}

      {activeTab === "ml" && (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-base">
                    Automatic Groups Map
                    <HelpTip text="Finds rows that look similar based on your number columns and plots them into color groups." />
                  </CardTitle>
                  <CardDescription>
                    Groups similar rows automatically using your number columns.
                  </CardDescription>
                </div>
                {clResp && (
                  <HowCalculatedPopover
                    title="How groups were found"
                    calculationDescription={clResp.meta.calculation_description}
                    rowsUsed={clResp.meta.rows_used}
                    totalRows={clResp.meta.total_rows}
                    columnsUsed={clResp.meta.columns_used}
                    filtersApplied={clResp.meta.filters_applied}
                  />
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              {clLoading && (
                <div className="flex items-center gap-2 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin text-accent-text" />
                  Finding natural groups in your numbers...
                </div>
              )}

              {!clLoading && clResp && !clResp.available && (
                <p className="text-sm text-muted-foreground">{clResp.unavailable_reason}</p>
              )}

              {!clLoading && clResp && clResp.available && (
                <>
                  <div className="flex flex-wrap gap-2 text-xs">
                    <Badge variant="primary">Found {clResp.chosen_k} groups</Badge>
                    <Badge variant="outline">
                      Columns used: {clResp.features_used.join(", ")}
                    </Badge>
                  </div>

                  <div className="h-72 w-full rounded-xl border border-border bg-background p-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart>
                        <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                        <XAxis type="number" dataKey="pc1" name="Axis 1" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                        <YAxis type="number" dataKey="pc2" name="Axis 2" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
                        <ZAxis range={[40, 40]} />
                        <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                        {Array.from({ length: Math.min(4, clResp.chosen_k) }, (_, cid) => (
                          <Scatter
                            key={cid}
                            name={`Group ${cid + 1}`}
                            data={clResp.points.filter((p) => p.cluster_id % 4 === cid)}
                            fill={DESIGN_TOKENS.chartPalette[cid % DESIGN_TOKENS.chartPalette.length]}
                          />
                        ))}
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>

                  <div>
                    <button
                      type="button"
                      onClick={() => setShowTech((v) => !v)}
                      className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent-text hover:underline"
                    >
                      {showTech ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                      Technical details (K-Means &amp; PCA score)
                    </button>
                    {showTech && (
                      <div className="font-tech mt-2 rounded-xl border border-border bg-background p-3 text-xs text-muted-foreground">
                        K-Means k={clResp.chosen_k} · Silhouette score: {clResp.silhouette_score.toFixed(3)} · PCA explained variance:{" "}
                        {clResp.pca_explained_variance.map((v) => `${(v * 100).toFixed(1)}%`).join(", ")}
                      </div>
                    )}
                  </div>
                </>
              )}
            </CardContent>
          </Card>

          {/* Optional prediction test */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Test What Predicts a Column</CardTitle>
              <CardDescription>
                Pick a column you want to explain, and we will test which other columns matter most.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-semibold text-muted-foreground">Column to explain</label>
                  <select
                    aria-label="Target Column"
                    value={targetCol}
                    onChange={(e) => setTargetCol(e.target.value)}
                    className="block rounded-lg border border-border bg-background px-2.5 py-1.5 text-sm"
                  >
                    {eligibleTargets.map((c) => (
                      <option key={c.name} value={c.name}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>
                <Button
                  type="button"
                  onClick={() => supMut.mutate()}
                  disabled={!targetCol || supMut.isPending}
                >
                  {supMut.isPending ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <BrainCircuit className="h-4 w-4" />
                  )}
                  Check Top Drivers
                </Button>
              </div>

              {supResult && !supResult.available && (
                <p className="text-sm text-warning">{supResult.unavailable_reason}</p>
              )}

              {supResult && supResult.available && (
                <div className="space-y-3 rounded-xl border border-border bg-background p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="primary">{supResult.task_type}</Badge>
                      <span className="text-muted-foreground">
                        Checked on {supResult.test_rows} unseen test rows
                      </span>
                    </div>
                    <HowCalculatedPopover
                      title="Driver check details"
                      calculationDescription={supResult.meta.calculation_description}
                      rowsUsed={supResult.meta.rows_used}
                      totalRows={supResult.meta.total_rows}
                      columnsUsed={supResult.meta.columns_used}
                      filtersApplied={supResult.meta.filters_applied}
                    />
                  </div>

                  {supResult.leakage_warnings.length > 0 && (
                    <div className="space-y-1 rounded-xl border border-warning/40 bg-warning/10 p-2.5 text-foreground">
                      <p className="flex items-center gap-1 font-semibold text-warning">
                        <AlertTriangle className="h-3.5 w-3.5" />
                        Heads-up about your columns
                      </p>
                      {supResult.leakage_warnings.map((w, i) => (
                        <p key={i} className="text-muted-foreground">{w}</p>
                      ))}
                    </div>
                  )}

                  {supResult.feature_importances.length > 0 && (
                    <div>
                      <p className="mb-1.5 font-semibold text-foreground">Most important columns</p>
                      <div className="grid gap-1 sm:grid-cols-2">
                        {supResult.feature_importances.slice(0, 6).map((fi) => (
                          <div key={fi.feature} className="flex justify-between rounded-lg bg-card px-2.5 py-1.5">
                            <span className="truncate">{fi.feature}</span>
                            <span className="font-numeric font-semibold">{fi.importance.toFixed(3)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

"use client";

import * as React from "react";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BrainCircuit,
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

const CLUSTER_COLORS = ["#6366f1", "#10b981", "#f59e0b", "#ec4899", "#06b6d4", "#a855f7"];

export default function EntitiesPage() {
  const { sessionId, activeTableId, setActiveTableId } = useSessionStore();
  const [activeTab, setActiveTab] = React.useState<"cohorts" | "ml">("cohorts");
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

  // Group cohort cells by cohort name for clean matrix rendering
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
            <Users className="h-5 w-5 text-indigo-400" />
            Entity Intelligence &amp; ML Studio
          </CardTitle>
          <CardDescription>
            Upload a dataset to unlock cohort retention, RFM segmentation, K-Means clustering, and leakage-guarded ML.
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
            <Badge variant="primary">Cohorts &amp; RFM</Badge>
            <Badge variant="secondary">K-Means + PCA &amp; Supervised ML</Badge>
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight">
            Entity Intelligence &amp; ML Studio
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Entity behavior anchored at your dataset&apos;s own max date, plus silhouette-selected clustering and 80/20 leakage-guarded predictive baselines.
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
        </div>
      </div>

      {/* Tab switcher */}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant={activeTab === "cohorts" ? "primary" : "outline"}
          size="sm"
          onClick={() => setActiveTab("cohorts")}
        >
          <Users className="h-4 w-4" />
          Entity Cohorts &amp; RFM
        </Button>
        <Button
          type="button"
          variant={activeTab === "ml" ? "primary" : "outline"}
          size="sm"
          onClick={() => setActiveTab("ml")}
        >
          <BrainCircuit className="h-4 w-4" />
          ML Studio (Clustering &amp; Predictive)
        </Button>
      </div>

      {activeTab === "cohorts" && (
        <>
          {entLoading && (
            <Card>
              <CardContent className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
                Computing entity repeat metrics, cohorts, and RFM segments...
              </CardContent>
            </Card>
          )}

          {!entLoading && entResp && !entResp.available && (
            <Card className="border-amber-500/30 bg-amber-500/5">
              <CardContent className="flex items-start gap-3 py-6 text-sm">
                <Lock className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
                <div>
                  <p className="font-semibold text-amber-300">Entity Module Role-Gated</p>
                  <p className="mt-1 text-muted-foreground">{entResp.unavailable_reason}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    Requires: {entResp.required_roles.join(", ")}
                  </p>
                </div>
              </CardContent>
            </Card>
          )}

          {!entLoading && entResp && entResp.available && (
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <p className="text-xs text-muted-foreground">
                  Entity key: <span className="font-semibold text-foreground">{entResp.entity_column}</span>
                  {entResp.reference_max_date && (
                    <> &middot; Reference max date: <span className="font-semibold text-foreground">{entResp.reference_max_date}</span></>
                  )}
                </p>
                <HowCalculatedPopover
                  title="Entity & RFM Calculation"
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
                    <CardDescription>Total Unique Entities</CardDescription>
                    <CardTitle className="text-2xl">{entResp.total_entities.toLocaleString()}</CardTitle>
                  </CardHeader>
                </Card>
                <Card>
                  <CardHeader className="pb-2">
                    <CardDescription>Repeat Entities (2+ records)</CardDescription>
                    <CardTitle className="text-2xl">{entResp.repeat_entities.toLocaleString()}</CardTitle>
                  </CardHeader>
                </Card>
                <Card>
                  <CardHeader className="pb-2">
                    <CardDescription>Repeat Rate</CardDescription>
                    <CardTitle className="text-2xl">{(entResp.repeat_rate * 100).toFixed(1)}%</CardTitle>
                  </CardHeader>
                </Card>
              </div>

              {/* RFM Table */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">RFM Segmentation</CardTitle>
                  <CardDescription>
                    Recency measured from dataset max date ({entResp.reference_max_date ?? "N/A"}) using{" "}
                    {entResp.metric_column ?? "record count"}.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {!entResp.rfm_available ? (
                    <p className="text-sm text-muted-foreground">{entResp.rfm_unavailable_reason}</p>
                  ) : (
                    <div className="overflow-x-auto rounded-lg border border-border">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-border bg-muted/50 text-muted-foreground">
                          <tr>
                            <th className="px-3 py-2 font-medium">Segment</th>
                            <th className="px-3 py-2 font-medium">Entities</th>
                            <th className="px-3 py-2 font-medium">Share</th>
                            <th className="px-3 py-2 font-medium">Avg Recency (days)</th>
                            <th className="px-3 py-2 font-medium">Avg Frequency</th>
                            <th className="px-3 py-2 font-medium">Avg Monetary ({entResp.metric_column})</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border/60">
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

              {/* Cohort Retention Matrix */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">Monthly Cohort Retention</CardTitle>
                  <CardDescription>
                    Share of first-period cohort entities returning in subsequent months (M+0 to M+5).
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {!entResp.cohort_available ? (
                    <p className="text-sm text-muted-foreground">{entResp.cohort_unavailable_reason}</p>
                  ) : (
                    <div className="overflow-x-auto rounded-lg border border-border">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-border bg-muted/50 text-muted-foreground">
                          <tr>
                            <th className="px-3 py-2 font-medium">Cohort</th>
                            {[0, 1, 2, 3, 4, 5].map((off) => (
                              <th key={off} className="px-3 py-2 font-medium">
                                M+{off}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border/60">
                          {cohortMatrix.map(([cohortName, offsets]) => (
                            <tr key={cohortName}>
                              <td className="px-3 py-2 font-medium">{cohortName}</td>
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
          {/* Clustering */}
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">Silhouette-Selected K-Means &amp; 2D PCA</CardTitle>
                  <CardDescription>
                    Automatically chooses cluster count k via silhouette score across standardized numeric measures.
                  </CardDescription>
                </div>
                {clResp && (
                  <HowCalculatedPopover
                    title="K-Means Clustering"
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
                  <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
                  Fitting K-Means clusters &amp; PCA projection...
                </div>
              )}

              {!clLoading && clResp && !clResp.available && (
                <p className="text-sm text-muted-foreground">{clResp.unavailable_reason}</p>
              )}

              {!clLoading && clResp && clResp.available && (
                <>
                  <div className="flex flex-wrap gap-3 text-xs">
                    <Badge variant="primary">Chosen k = {clResp.chosen_k}</Badge>
                    <Badge variant="secondary">Silhouette: {clResp.silhouette_score.toFixed(3)}</Badge>
                    <Badge variant="outline">
                      Features: {clResp.features_used.join(", ")}
                    </Badge>
                  </div>

                  <div className="h-72 w-full rounded-lg border border-border/70 p-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" />
                        <XAxis type="number" dataKey="pc1" name="PC1" tick={{ fontSize: 11 }} />
                        <YAxis type="number" dataKey="pc2" name="PC2" tick={{ fontSize: 11 }} />
                        <ZAxis range={[40, 40]} />
                        <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                        {Array.from({ length: clResp.chosen_k }, (_, cid) => (
                          <Scatter
                            key={cid}
                            name={`Cluster ${cid}`}
                            data={clResp.points.filter((p) => p.cluster_id === cid)}
                            fill={CLUSTER_COLORS[cid % CLUSTER_COLORS.length]}
                          />
                        ))}
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                </>
              )}
            </CardContent>
          </Card>

          {/* Opt-in Supervised Baseline */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Opt-In Supervised Baseline (Leakage-Guarded)</CardTitle>
              <CardDescription>
                Train an exploratory 80/20 split model on any column. IDs and high-cardinality keys are excluded automatically.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-medium text-muted-foreground">Target Column</label>
                  <select
                    aria-label="Target Column"
                    value={targetCol}
                    onChange={(e) => setTargetCol(e.target.value)}
                    className="block rounded-md border border-border bg-background px-2.5 py-1.5 text-sm"
                  >
                    {eligibleTargets.map((c) => (
                      <option key={c.name} value={c.name}>
                        {c.name} ({c.physical_type})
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
                  Train Exploratory Baseline
                </Button>
              </div>

              {supResult && !supResult.available && (
                <p className="text-sm text-amber-300">{supResult.unavailable_reason}</p>
              )}

              {supResult && supResult.available && (
                <div className="space-y-3 rounded-lg border border-border p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="primary">{supResult.task_type}</Badge>
                      <Badge variant="outline">{supResult.model_name}</Badge>
                      <span className="text-muted-foreground">
                        Train {supResult.train_rows} / Test {supResult.test_rows}
                      </span>
                    </div>
                    <HowCalculatedPopover
                      title="Supervised ML Baseline"
                      calculationDescription={supResult.meta.calculation_description}
                      rowsUsed={supResult.meta.rows_used}
                      totalRows={supResult.meta.total_rows}
                      columnsUsed={supResult.meta.columns_used}
                      filtersApplied={supResult.meta.filters_applied}
                    />
                  </div>

                  <div className="flex flex-wrap gap-4 text-sm font-semibold">
                    {Object.entries(supResult.metrics).map(([k, v]) => (
                      <span key={k}>
                        {k}: {v.toFixed(4)}
                      </span>
                    ))}
                  </div>

                  {supResult.leakage_warnings.length > 0 && (
                    <div className="space-y-1 rounded-md border border-amber-500/30 bg-amber-500/10 p-2.5 text-amber-200">
                      <p className="flex items-center gap-1 font-semibold">
                        <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                        Leakage &amp; Caveat Warnings
                      </p>
                      {supResult.leakage_warnings.map((w, i) => (
                        <p key={i}>{w}</p>
                      ))}
                    </div>
                  )}

                  {supResult.feature_importances.length > 0 && (
                    <div>
                      <p className="mb-1.5 font-semibold text-muted-foreground">Top Predictive Features</p>
                      <div className="grid gap-1 sm:grid-cols-2">
                        {supResult.feature_importances.slice(0, 6).map((fi) => (
                          <div key={fi.feature} className="flex justify-between rounded bg-muted/30 px-2.5 py-1">
                            <span className="truncate">{fi.feature}</span>
                            <span className="font-mono">{fi.importance.toFixed(4)}</span>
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

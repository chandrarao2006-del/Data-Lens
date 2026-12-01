"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Database, FileUp, Loader2, RefreshCw, Save } from "lucide-react";
import {
  getSessionTables,
  getTableProfile,
  updateTableMapping,
  type DatasetDomain,
  type PhysicalType,
  type SemanticRole,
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
import { CapabilityCard } from "@/components/schema/CapabilityCard";
import { CleaningWorkbench } from "@/components/schema/CleaningWorkbench";
import { QualityScoreCard } from "@/components/schema/QualityScoreCard";
import { CustomChartTab } from "@/components/explorer/CustomChartTab";
import { DataGridTab } from "@/components/explorer/DataGridTab";
import { PivotBuilderTab } from "@/components/explorer/PivotBuilderTab";

const PHYSICAL_TYPES: PhysicalType[] = [
  "integer",
  "float",
  "currency",
  "percentage",
  "boolean",
  "datetime",
  "category",
  "text",
  "identifier",
  "geography",
  "contact",
  "empty",
];

const SEMANTIC_ROLES: SemanticRole[] = [
  "date",
  "entity_id",
  "transaction_id",
  "measure",
  "revenue",
  "cost",
  "profit",
  "price",
  "quantity",
  "discount",
  "dimension",
  "category",
  "geography",
  "status",
  "rating",
  "duration",
  "target",
  "text_note",
];

const DOMAINS: Array<{ value: DatasetDomain; label: string }> = [
  { value: "ecommerce_retail", label: "Sales & E-commerce" },
  { value: "finance_accounting", label: "Finance & Accounting" },
  { value: "hr_workforce", label: "HR & Workforce" },
  { value: "healthcare", label: "Healthcare & Clinical" },
  { value: "education", label: "Education & Academic" },
  { value: "marketing_web", label: "Marketing & Web Analytics" },
  { value: "operations_logistics", label: "Operations & Logistics" },
  { value: "iot_sensor", label: "IoT & Telemetry" },
  { value: "survey_feedback", label: "Survey & Feedback" },
  { value: "generic", label: "Generic Tabular" },
];

export default function ExplorerPage() {
  const queryClient = useQueryClient();
  const { sessionId, activeTableId, setActiveTableId } = useSessionStore();

  const { data: tablesResp, isLoading: tablesLoading } = useQuery({
    queryKey: ["session-tables", sessionId],
    queryFn: () => getSessionTables(sessionId!),
    enabled: Boolean(sessionId),
  });

  const tables = React.useMemo(() => tablesResp?.tables ?? [], [tablesResp]);
  const effectiveTableId = activeTableId && tables.some((t) => t.table_id === activeTableId)
    ? activeTableId
    : tables[0]?.table_id ?? null;

  React.useEffect(() => {
    if (effectiveTableId && effectiveTableId !== activeTableId) {
      setActiveTableId(effectiveTableId);
    }
  }, [effectiveTableId, activeTableId, setActiveTableId]);

  const {
    data: profile,
    isLoading: profileLoading,
    refetch,
  } = useQuery({
    queryKey: ["table-profile", sessionId, effectiveTableId],
    queryFn: () => getTableProfile(sessionId!, effectiveTableId!),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  const [domainDraft, setDomainDraft] = React.useState<DatasetDomain>("generic");
  const [colDrafts, setColDrafts] = React.useState<
    Record<string, { physical_type: PhysicalType; semantic_role: SemanticRole }>
  >({});
  const [isSaving, setIsSaving] = React.useState(false);
  const [saveNotice, setSaveNotice] = React.useState<string | null>(null);
  const [activeTab, setActiveTab] = React.useState<
    "schema" | "grid" | "pivot" | "chart" | "cleaning"
  >("schema");

  const activeTableSummary = tables.find((t) => t.table_id === effectiveTableId);

  React.useEffect(() => {
    if (!profile) return;
    setDomainDraft(profile.domain.domain);
    const next: Record<string, { physical_type: PhysicalType; semantic_role: SemanticRole }> = {};
    for (const col of profile.columns) {
      next[col.name] = {
        physical_type: col.physical_type,
        semantic_role: col.semantic_role,
      };
    }
    setColDrafts(next);
  }, [profile]);

  const handleSaveMapping = async () => {
    if (!sessionId || !effectiveTableId || !profile) return;
    setIsSaving(true);
    setSaveNotice(null);
    try {
      const updated = await updateTableMapping(sessionId, effectiveTableId, {
        domain_override: domainDraft,
        column_overrides: profile.columns.map((c) => ({
          column_name: c.name,
          physical_type: colDrafts[c.name]?.physical_type ?? c.physical_type,
          semantic_role: colDrafts[c.name]?.semantic_role ?? c.semantic_role,
        })),
      });
      queryClient.setQueryData(["table-profile", sessionId, effectiveTableId], updated);
      setSaveNotice("Schema mapping saved and capabilities recomputed.");
    } finally {
      setIsSaving(false);
    }
  };

  if (tablesLoading) {
    return (
      <div className="mx-auto max-w-6xl py-12 text-center text-sm text-muted-foreground">
        Loading session tables...
      </div>
    );
  }

  if (tables.length === 0) {
    return (
      <div className="mx-auto max-w-3xl space-y-6">
        <Badge variant="outline">Schema &amp; Data Explorer</Badge>
        <Card className="border-dashed">
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/15 text-primary">
                <Database className="h-5 w-5" />
              </div>
              <div>
                <CardTitle>No dataset loaded yet</CardTitle>
                <CardDescription>
                  Upload a file first to inspect column profiles, Data Quality Score,
                  and semantic role mappings.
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
              Upload Dataset
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <Badge variant="outline" className="mb-2">
            Profiling &amp; Semantic Mapping
          </Badge>
          <h1 className="text-2xl font-semibold tracking-tight">
            Schema Intelligence &amp; Data Explorer
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Review Data Quality Score, unlocked capabilities, and override inferred
            types, semantic roles, or dataset domain anytime.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Select active table"
            value={effectiveTableId ?? ""}
            onChange={(e) => setActiveTableId(e.target.value)}
            className="h-9 rounded-lg border border-border bg-card px-3 text-sm"
          >
            {tables.map((t) => (
              <option key={t.table_id} value={t.table_id}>
                {t.display_name} ({t.row_count.toLocaleString()} rows)
              </option>
            ))}
          </select>
          <Button type="button" variant="outline" size="sm" onClick={() => refetch()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </Button>
        </div>
      </div>

      {profileLoading || !profile ? (
        <Card>
          <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Computing column profile &amp; quality score...
          </CardContent>
        </Card>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2 border-b border-border pb-2">
            <Button
              type="button"
              size="sm"
              variant={activeTab === "schema" ? "primary" : "ghost"}
              onClick={() => setActiveTab("schema")}
            >
              Schema &amp; Quality
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "grid" ? "primary" : "ghost"}
              onClick={() => setActiveTab("grid")}
            >
              Browse &amp; Filter Grid
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "pivot" ? "primary" : "ghost"}
              onClick={() => setActiveTab("pivot")}
            >
              Pivot &amp; Group-By
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "chart" ? "primary" : "ghost"}
              onClick={() => setActiveTab("chart")}
            >
              Custom Chart Builder
            </Button>
            <Button
              type="button"
              size="sm"
              variant={activeTab === "cleaning" ? "primary" : "ghost"}
              onClick={() => setActiveTab("cleaning")}
            >
              Data Cleaning &amp; Undo
            </Button>
          </div>

          {activeTab === "cleaning" && sessionId && effectiveTableId ? (
            <CleaningWorkbench
              sessionId={sessionId}
              tableId={effectiveTableId}
              columns={profile.columns}
              changelog={activeTableSummary?.changelog ?? []}
            />
          ) : activeTab === "grid" && sessionId && effectiveTableId ? (
            <DataGridTab
              sessionId={sessionId}
              tableId={effectiveTableId}
              tableName={profile.display_name}
            />
          ) : activeTab === "pivot" && sessionId && effectiveTableId ? (
            <PivotBuilderTab
              sessionId={sessionId}
              tableId={effectiveTableId}
              tableName={profile.display_name}
              columns={profile.columns}
            />
          ) : activeTab === "chart" && sessionId && effectiveTableId ? (
            <CustomChartTab
              sessionId={sessionId}
              tableId={effectiveTableId}
              tableName={profile.display_name}
              columns={profile.columns}
            />
          ) : (
            <>
              <CapabilityCard capabilities={profile.capabilities} domain={profile.domain} />
              <QualityScoreCard quality={profile.quality} />

          {/* Interactive Schema Mapping Table */}
          <Card>
            <CardHeader>
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <div>
                  <CardTitle>Column Profiles &amp; Role Mapping</CardTitle>
                  <CardDescription>
                    Override any physical type, semantic role, or dataset domain—Data Lens
                    immediately recomputes available analytics.
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <select
                    aria-label="Dataset domain"
                    value={domainDraft}
                    onChange={(e) => setDomainDraft(e.target.value as DatasetDomain)}
                    className="h-9 rounded-lg border border-border bg-background px-3 text-xs"
                  >
                    {DOMAINS.map((d) => (
                      <option key={d.value} value={d.value}>
                        Domain: {d.label}
                      </option>
                    ))}
                  </select>
                  <Button type="button" size="sm" disabled={isSaving} onClick={handleSaveMapping}>
                    {isSaving ? (
                      <>
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        Recomputing...
                      </>
                    ) : (
                      <>
                        <Save className="h-3.5 w-3.5" />
                        Save Mapping &amp; Recompute
                      </>
                    )}
                  </Button>
                </div>
              </div>
              {saveNotice && <p className="text-xs text-secondary">{saveNotice}</p>}
            </CardHeader>

            <CardContent>
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-muted/50">
                    <tr>
                      <th className="px-3 py-2.5 font-medium">Column Label</th>
                      <th className="px-3 py-2.5 font-medium">Physical Type</th>
                      <th className="px-3 py-2.5 font-medium">Semantic Role</th>
                      <th className="px-3 py-2.5 font-medium">Conf.</th>
                      <th className="px-3 py-2.5 font-medium">Missing</th>
                      <th className="px-3 py-2.5 font-medium">Unique</th>
                      <th className="px-3 py-2.5 font-medium">Summary Statistics</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {profile.columns.map((col) => {
                      const draft = colDrafts[col.name] ?? {
                        physical_type: col.physical_type,
                        semantic_role: col.semantic_role,
                      };

                      let summaryText = "—";
                      if (col.min_value !== null && col.min_value !== undefined && col.max_value !== null && col.max_value !== undefined) {
                        const fmt = (v: number) =>
                          col.physical_type === "percentage"
                            ? `${(v * 100).toFixed(1)}%`
                            : v.toLocaleString(undefined, { maximumFractionDigits: 2 });
                        summaryText = `min ${fmt(col.min_value)} · med ${fmt(col.median ?? col.min_value)} · max ${fmt(col.max_value)}`;
                        if (col.iqr_outlier_count > 0) {
                          summaryText += ` · ${col.iqr_outlier_count} IQR outlier(s)`;
                        }
                      } else if (col.date_min && col.date_max) {
                        summaryText = `${col.date_min.slice(0, 10)} → ${col.date_max.slice(0, 10)}`;
                      } else if (col.top_values.length > 0) {
                        summaryText = col.top_values
                          .slice(0, 3)
                          .map((tv) => `${tv.value} (${tv.count})`)
                          .join(", ");
                      }

                      return (
                        <tr key={col.name} className="hover:bg-accent/30">
                          <td className="px-3 py-2.5 font-medium">
                            <div className="flex items-center gap-1.5">
                              <span>{col.name}</span>
                              {col.is_high_cardinality && (
                                <Badge variant="outline" className="text-[10px]">
                                  high-card
                                </Badge>
                              )}
                            </div>
                          </td>
                          <td className="px-3 py-2.5">
                            <select
                              aria-label={`Physical type for ${col.name}`}
                              value={draft.physical_type}
                              onChange={(e) =>
                                setColDrafts((prev) => ({
                                  ...prev,
                                  [col.name]: {
                                    ...draft,
                                    physical_type: e.target.value as PhysicalType,
                                  },
                                }))
                              }
                              className="rounded border border-border bg-background px-2 py-1 text-xs"
                            >
                              {PHYSICAL_TYPES.map((pt) => (
                                <option key={pt} value={pt}>
                                  {pt}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="px-3 py-2.5">
                            <select
                              aria-label={`Semantic role for ${col.name}`}
                              value={draft.semantic_role}
                              onChange={(e) =>
                                setColDrafts((prev) => ({
                                  ...prev,
                                  [col.name]: {
                                    ...draft,
                                    semantic_role: e.target.value as SemanticRole,
                                  },
                                }))
                              }
                              className="rounded border border-border bg-background px-2 py-1 text-xs"
                            >
                              {SEMANTIC_ROLES.map((sr) => (
                                <option key={sr} value={sr}>
                                  {sr}
                                </option>
                              ))}
                            </select>
                          </td>
                          <td className="font-numeric px-3 py-2.5">
                            <Badge variant={col.user_overridden ? "primary" : "outline"} className="text-[10px]">
                              {col.user_overridden
                                ? "Override"
                                : `${Math.round(col.role_confidence * 100)}%`}
                            </Badge>
                          </td>
                          <td className="font-numeric px-3 py-2.5 text-muted-foreground">
                            {col.missing_pct.toFixed(1)}%
                          </td>
                          <td className="font-numeric px-3 py-2.5 text-muted-foreground">
                            {col.unique_count.toLocaleString()}
                          </td>
                          <td className="font-numeric max-w-xs truncate px-3 py-2.5 text-muted-foreground">
                            {summaryText}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
            </>
          )}
        </>
      )}
    </div>
  );
}

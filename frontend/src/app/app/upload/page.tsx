"use client";

import * as React from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  ArrowRight,
  Calendar,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  History,
  Loader2,
  Trash2,
  UploadCloud,
} from "lucide-react";
import {
  commitUploads,
  inspectUploads,
  listDemoPresets,
  loadDemoPreset,
  type CommitItemOption,
  type InspectUploadResponse,
  type LoadedTableSummary,
} from "@/lib/api";
import { cn } from "@/lib/utils";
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

const PROGRESS_STAGES = [
  "Reading",
  "Inspecting columns",
  "Missing values",
  "Duplicates",
  "Types",
  "Statistics",
  "Preparing visuals",
] as const;

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function formatCellValue(val: unknown, physicalHint?: string | null): string {
  if (val === null || val === undefined) return "—";
  if (physicalHint === "percentage" && typeof val === "number") {
    return `${(val * 100).toFixed(2)}%`;
  }
  if (typeof val === "number") {
    return Number.isInteger(val) ? val.toLocaleString() : val.toLocaleString(undefined, { maximumFractionDigits: 4 });
  }
  if (typeof val === "boolean") return val ? "true" : "false";
  return String(val);
}

export default function UploadPage() {
  const queryClient = useQueryClient();
  const { sessionId, ensureSession, setActiveTableId } = useSessionStore();
  const fileInputRef = React.useRef<HTMLInputElement | null>(null);

  const [files, setFiles] = React.useState<File[]>([]);
  const [isDragging, setIsDragging] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);
  const [isInspecting, setIsInspecting] = React.useState(false);
  const [inspectResult, setInspectResult] = React.useState<InspectUploadResponse | null>(null);
  const [itemOptions, setItemOptions] = React.useState<Record<string, CommitItemOption>>({});

  const [isCommitting, setIsCommitting] = React.useState(false);
  const [loadingPresetId, setLoadingPresetId] = React.useState<string | null>(null);
  const [activeStageIdx, setActiveStageIdx] = React.useState(0);
  const [committedTables, setCommittedTables] = React.useState<LoadedTableSummary[]>([]);
  const [selectedPreviewId, setSelectedPreviewId] = React.useState<string | null>(null);

  const { data: presets } = useQuery({
    queryKey: ["demo-presets"],
    queryFn: listDemoPresets,
  });

  const handleLoadPreset = async (presetId: string) => {
    setErrorMsg(null);
    setLoadingPresetId(presetId);
    try {
      const sid = sessionId ?? (await ensureSession());
      if (!sid) {
        throw new Error("Could not establish an active session with the backend.");
      }
      const res = await loadDemoPreset(sid, presetId);
      setCommittedTables(res.tables);
      if (res.tables.length > 0) {
        setSelectedPreviewId(res.tables[0].table_id);
        setActiveTableId(res.tables[0].table_id);
      }
      await queryClient.invalidateQueries({ queryKey: ["session-tables", sid] });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load demo dataset.");
    } finally {
      setLoadingPresetId(null);
    }
  };

  const addFiles = (incoming: FileList | File[]) => {
    setErrorMsg(null);
    setInspectResult(null);
    setCommittedTables([]);
    const incomingArr = Array.from(incoming);
    setFiles((prev) => {
      const existingNames = new Set(prev.map((f) => `${f.name}:${f.size}`));
      const uniqueNew = incomingArr.filter(
        (f) => !existingNames.has(`${f.name}:${f.size}`)
      );
      return [...prev, ...uniqueNew];
    });
  };

  const removeFile = (index: number) => {
    setFiles((prev) => prev.filter((_, idx) => idx !== index));
    setInspectResult(null);
    setErrorMsg(null);
  };

  const handleInspect = async () => {
    if (files.length === 0) return;
    setErrorMsg(null);
    setIsInspecting(true);
    try {
      const sid = sessionId ?? (await ensureSession());
      if (!sid) {
        throw new Error("Could not establish an active session with the backend.");
      }
      const res = await inspectUploads(files, sid);
      setInspectResult(res);

      const defaults: Record<string, CommitItemOption> = {};
      for (const item of res.items) {
        defaults[item.item_id] = {
          item_id: item.item_id,
          selected_sheets: item.sheets.length > 0 ? [item.sheets[0]] : [],
          load_sheets_separately: true,
          selected_archive_files: item.archive_files,
          header_row: item.suggested_header_row,
          date_order: item.date_ambiguities.length > 0 ? "DMY" : "auto",
        };
      }
      setItemOptions(defaults);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "File inspection failed.");
    } finally {
      setIsInspecting(false);
    }
  };

  const handleCommit = async () => {
    if (!inspectResult) return;
    setErrorMsg(null);
    setIsCommitting(true);
    setActiveStageIdx(0);

    const interval = window.setInterval(() => {
      setActiveStageIdx((prev) => (prev < PROGRESS_STAGES.length - 1 ? prev + 1 : prev));
    }, 280);

    try {
      const sid = sessionId ?? (await ensureSession());
      if (!sid) {
        throw new Error("Could not establish an active session.");
      }
      const res = await commitUploads(
        {
          staged_upload_id: inspectResult.staged_upload_id,
          options: Object.values(itemOptions),
        },
        sid
      );
      setActiveStageIdx(PROGRESS_STAGES.length - 1);
      setCommittedTables(res.tables);
      if (res.tables.length > 0) {
        setSelectedPreviewId(res.tables[0].table_id);
        setActiveTableId(res.tables[0].table_id);
      }
      setInspectResult(null);
      setFiles([]);
      await queryClient.invalidateQueries({ queryKey: ["session-tables", sid] });
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to process uploaded files.");
    } finally {
      window.clearInterval(interval);
      setIsCommitting(false);
    }
  };

  const updateOption = (itemId: string, patch: Partial<CommitItemOption>) => {
    setItemOptions((prev) => ({
      ...prev,
      [itemId]: { ...prev[itemId], ...patch, item_id: itemId },
    }));
  };

  const activePreviewTable =
    committedTables.find((t) => t.table_id === selectedPreviewId) ?? committedTables[0];

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <Badge variant="outline" className="mb-2">
            Universal Ingestion
          </Badge>
          <h1 className="text-2xl font-semibold tracking-tight">Upload Dataset</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload single or multiple CSV, TSV, TXT, Excel, JSON, Parquet, or ZIP files.
            Raw files remain immutable.
          </p>
        </div>
        {committedTables.length > 0 && (
          <div className="flex flex-wrap gap-2.5">
            <Link
              href="/app/explorer"
              className="inline-flex h-10 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
            >
              Inspect Profile &amp; Quality
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/app"
              className="inline-flex h-10 items-center gap-2 rounded-lg border border-border bg-card px-4 text-sm font-medium text-foreground hover:bg-accent transition-colors"
            >
              Go to Overview
            </Link>
          </div>
        )}
      </div>

      {/* Demo Data Presets (Clearly labeled Demo data) */}
      {presets && presets.length > 0 && (
        <Card>
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Database className="h-4 w-4 text-primary" />
                  Quick-Start Demo Datasets
                </CardTitle>
                <CardDescription>
                  Explore Data Lens immediately with multi-domain demo files. All preset tables carry a Demo data label.
                </CardDescription>
              </div>
              <Badge variant="warning">Demo data</Badge>
            </div>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-3">
            {presets.map((p) => (
              <div
                key={p.preset_id}
                className="flex flex-col justify-between rounded-lg border border-border/80 bg-background/50 p-3"
              >
                <div className="space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold">{p.title}</span>
                  </div>
                  <p className="text-[11px] text-muted-foreground">{p.description}</p>
                  <Badge variant="outline" className="text-[10px]">
                    {p.data_source_label} &middot; {p.table_count} table(s)
                  </Badge>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="mt-3 w-full"
                  disabled={loadingPresetId !== null || isCommitting}
                  onClick={() => handleLoadPreset(p.preset_id)}
                >
                  {loadingPresetId === p.preset_id ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : null}
                  Load Demo Dataset
                </Button>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* Dropzone */}
      <Card>
        <CardContent className="pt-6">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setIsDragging(false);
              if (e.dataTransfer.files.length > 0) {
                addFiles(e.dataTransfer.files);
              }
            }}
            className={cn(
              "flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors",
              isDragging
                ? "border-primary bg-primary/10"
                : "border-border bg-background/40 hover:border-primary/50"
            )}
          >
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-primary/15 text-primary">
              <UploadCloud className="h-6 w-6" />
            </div>
            <p className="text-sm font-medium">
              Drag &amp; drop files here, or browse from your computer
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Supports CSV, TSV, TXT, XLSX, XLS, XLSM, JSON, Parquet, and ZIP (max 25 MB per file)
            </p>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".csv,.tsv,.txt,.xlsx,.xls,.xlsm,.json,.parquet,.zip"
              className="hidden"
              onChange={(e) => {
                if (e.target.files && e.target.files.length > 0) {
                  addFiles(e.target.files);
                  e.target.value = "";
                }
              }}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="mt-4"
              onClick={() => fileInputRef.current?.click()}
            >
              Browse Files
            </Button>
          </div>

          {files.length > 0 && (
            <div className="mt-5 space-y-2.5">
              <div className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Selected files ({files.length})</span>
                <Button
                  type="button"
                  size="sm"
                  disabled={isInspecting || isCommitting}
                  onClick={handleInspect}
                >
                  {isInspecting ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Validating...
                    </>
                  ) : (
                    "Inspect & Validate"
                  )}
                </Button>
              </div>
              <div className="divide-y divide-border rounded-lg border border-border">
                {files.map((file, idx) => (
                  <div
                    key={`${file.name}-${file.size}`}
                    className="flex items-center justify-between px-4 py-2.5 text-sm"
                  >
                    <div className="flex items-center gap-3 overflow-hidden">
                      <FileSpreadsheet className="h-4 w-4 shrink-0 text-primary" />
                      <span className="truncate font-medium">{file.name}</span>
                      <span className="font-numeric shrink-0 text-xs text-muted-foreground">
                        {formatBytes(file.size)}
                      </span>
                    </div>
                    <button
                      type="button"
                      aria-label={`Remove ${file.name}`}
                      onClick={() => removeFile(idx)}
                      className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-destructive"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {errorMsg && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-2.5 rounded-lg border border-destructive/40 bg-destructive/10 p-3.5 text-sm text-destructive"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Inspection & Disambiguation Options */}
      {inspectResult && (
        <Card>
          <CardHeader>
            <CardTitle>Confirm Parsing &amp; Sheet Options</CardTitle>
            <CardDescription>
              Files passed extension and magic-byte verification. Review detected settings
              before loading into Parquet.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {inspectResult.items.map((item) => {
              const opt = itemOptions[item.item_id];
              return (
                <div
                  key={item.item_id}
                  className="space-y-3 rounded-xl border border-border bg-background/50 p-4"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-sm">{item.filename}</span>
                      <Badge variant="secondary">{item.detected_format.toUpperCase()}</Badge>
                      {item.encoding && (
                        <Badge variant="outline" className="font-mono text-[11px]">
                          {item.encoding}
                        </Badge>
                      )}
                      {item.delimiter && (
                        <Badge variant="outline" className="font-mono text-[11px]">
                          delim: {item.delimiter === "\t" ? "\\t" : item.delimiter}
                        </Badge>
                      )}
                    </div>
                    <span className="font-numeric text-xs text-muted-foreground">
                      {formatBytes(item.size_bytes)}
                    </span>
                  </div>

                  {item.warnings.map((warn) => (
                    <p key={warn} className="text-xs text-warning">
                      {warn}
                    </p>
                  ))}

                  {/* Multi-sheet Excel selector */}
                  {item.sheets.length > 1 && opt && (
                    <div className="space-y-2 rounded-lg border border-border bg-card/60 p-3">
                      <p className="text-xs font-medium">
                        Select Excel worksheets ({item.sheets.length} found)
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {item.sheets.map((sheet) => {
                          const checked = opt.selected_sheets?.includes(sheet) ?? false;
                          return (
                            <label
                              key={sheet}
                              className="flex cursor-pointer items-center gap-1.5 rounded-md border border-border px-2.5 py-1 text-xs"
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  const prev = opt.selected_sheets ?? [];
                                  const next = e.target.checked
                                    ? [...prev, sheet]
                                    : prev.filter((s) => s !== sheet);
                                  updateOption(item.item_id, {
                                    selected_sheets: next.length ? next : [sheet],
                                  });
                                }}
                              />
                              {sheet}
                            </label>
                          );
                        })}
                      </div>
                      <label className="flex items-center gap-2 text-xs text-muted-foreground">
                        <input
                          type="checkbox"
                          checked={opt.load_sheets_separately ?? true}
                          onChange={(e) =>
                            updateOption(item.item_id, {
                              load_sheets_separately: e.target.checked,
                            })
                          }
                        />
                        Load selected sheets as separate tables
                      </label>
                    </div>
                  )}

                  {/* ZIP archive member selector */}
                  {item.archive_files.length > 0 && opt && (
                    <div className="space-y-2 rounded-lg border border-border bg-card/60 p-3">
                      <p className="text-xs font-medium">
                        Archive contents ({item.archive_files.length} supported file(s))
                      </p>
                      <div className="flex flex-wrap gap-2">
                        {item.archive_files.map((member) => {
                          const checked = opt.selected_archive_files?.includes(member) ?? true;
                          return (
                            <label
                              key={member}
                              className="flex cursor-pointer items-center gap-1.5 rounded-md border border-border px-2.5 py-1 text-xs"
                            >
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  const prev = opt.selected_archive_files ?? [];
                                  const next = e.target.checked
                                    ? [...prev, member]
                                    : prev.filter((m) => m !== member);
                                  updateOption(item.item_id, {
                                    selected_archive_files: next.length ? next : [member],
                                  });
                                }}
                              />
                              {member}
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {/* Date ambiguity prompt */}
                  {item.date_ambiguities.length > 0 && opt && (
                    <div className="space-y-2 rounded-lg border border-warning/40 bg-warning/10 p-3">
                      <div className="flex items-center gap-2 text-xs font-medium text-warning">
                        <Calendar className="h-3.5 w-3.5" />
                        Ambiguous date format detected in{" "}
                        {item.date_ambiguities.map((d) => d.column_name).join(", ")}
                      </div>
                      <p className="text-xs text-muted-foreground">
                        Samples:{" "}
                        <span className="font-mono">
                          {item.date_ambiguities[0].sample_values.join(", ")}
                        </span>
                      </p>
                      <div className="flex flex-wrap gap-4 text-xs">
                        <label className="flex cursor-pointer items-center gap-1.5">
                          <input
                            type="radio"
                            name={`date-order-${item.item_id}`}
                            checked={opt.date_order === "DMY"}
                            onChange={() => updateOption(item.item_id, { date_order: "DMY" })}
                          />
                          DD/MM/YYYY (Day first)
                        </label>
                        <label className="flex cursor-pointer items-center gap-1.5">
                          <input
                            type="radio"
                            name={`date-order-${item.item_id}`}
                            checked={opt.date_order === "MDY"}
                            onChange={() => updateOption(item.item_id, { date_order: "MDY" })}
                          />
                          MM/DD/YYYY (Month first)
                        </label>
                      </div>
                    </div>
                  )}

                  {/* Header row override */}
                  {["csv", "tsv", "txt", "xlsx", "xls", "xlsm"].includes(item.detected_format) &&
                    opt && (
                      <div className="flex items-center gap-2 text-xs text-muted-foreground">
                        <label htmlFor={`hdr-${item.item_id}`}>Header row index (0-based):</label>
                        <input
                          id={`hdr-${item.item_id}`}
                          type="number"
                          min={0}
                          max={25}
                          value={opt.header_row ?? 0}
                          onChange={(e) =>
                            updateOption(item.item_id, {
                              header_row: Math.max(0, Number(e.target.value) || 0),
                            })
                          }
                          className="font-numeric w-16 rounded border border-border bg-background px-2 py-1 text-foreground"
                        />
                      </div>
                    )}
                </div>
              );
            })}

            <div className="flex justify-end">
              <Button type="button" disabled={isCommitting} onClick={handleCommit}>
                {isCommitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Processing Dataset...
                  </>
                ) : (
                  "Process & Load Data"
                )}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Staged Progress Indicator */}
      {isCommitting && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Ingesting &amp; Normalizing</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="grid gap-2.5 sm:grid-cols-2 md:grid-cols-4">
              {PROGRESS_STAGES.map((stage, idx) => {
                const done = idx < activeStageIdx;
                const current = idx === activeStageIdx;
                return (
                  <div
                    key={stage}
                    className={cn(
                      "flex items-center gap-2 rounded-lg border px-3 py-2 text-xs",
                      done && "border-secondary/40 bg-secondary/10 text-secondary",
                      current && "border-primary/50 bg-primary/10 text-primary font-medium",
                      !done && !current && "border-border text-muted-foreground"
                    )}
                  >
                    {done ? (
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                    ) : current ? (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" />
                    ) : (
                      <span className="h-2 w-2 rounded-full bg-muted-foreground/40" />
                    )}
                    <span>{stage}</span>
                  </div>
                );
              })}
            </div>
          </CardContent>
        </Card>
      )}

      {/* Loaded Preview & Change Log */}
      {committedTables.length > 0 && activePreviewTable && (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-secondary" />
                  <CardTitle>Loaded {committedTables.length} Table(s)</CardTitle>
                </div>
                <CardDescription className="mt-1">
                  Showing preview for{" "}
                  <strong className="text-foreground">{activePreviewTable.display_name}</strong> (
                  <span className="font-numeric">
                    {activePreviewTable.row_count.toLocaleString()}
                  </span>{" "}
                  rows ×{" "}
                  <span className="font-numeric">{activePreviewTable.column_count}</span> columns)
                </CardDescription>
              </div>
              {committedTables.length > 1 && (
                <div className="flex flex-wrap gap-1.5">
                  {committedTables.map((t) => (
                    <Button
                      key={t.table_id}
                      type="button"
                      size="sm"
                      variant={t.table_id === activePreviewTable.table_id ? "primary" : "outline"}
                      onClick={() => setSelectedPreviewId(t.table_id)}
                    >
                      {t.display_name}
                    </Button>
                  ))}
                </div>
              )}
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            {activePreviewTable.changelog.length > 0 && (
              <div className="rounded-lg border border-border bg-background/50 p-3.5">
                <div className="mb-2 flex items-center gap-2 text-xs font-medium">
                  <History className="h-3.5 w-3.5 text-primary" />
                  Automatic Normalization Change Log (Reversible)
                </div>
                <ul className="space-y-1 text-xs text-muted-foreground">
                  {activePreviewTable.changelog.map((entry) => (
                    <li key={entry.entry_id} className="flex items-center justify-between gap-2">
                      <span>• {entry.description}</span>
                      <Badge variant="outline" className="text-[10px]">
                        {entry.action}
                      </Badge>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="overflow-x-auto rounded-lg border border-border">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-border bg-muted/50">
                  <tr>
                    {activePreviewTable.columns.map((col) => (
                      <th key={col.name} className="whitespace-nowrap px-3 py-2.5 font-medium">
                        <div className="flex items-center gap-1.5">
                          <span>{col.name}</span>
                          <Badge variant="outline" className="font-mono text-[10px]">
                            {col.physical_type_hint ?? col.dtype}
                          </Badge>
                        </div>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {activePreviewTable.preview_rows.slice(0, 15).map((row, idx) => (
                    <tr key={idx} className="hover:bg-accent/40">
                      {activePreviewTable.columns.map((col) => (
                        <td
                          key={col.name}
                          className="font-numeric whitespace-nowrap px-3 py-2 text-muted-foreground"
                        >
                          {formatCellValue(row[col.name], col.physical_type_hint)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}

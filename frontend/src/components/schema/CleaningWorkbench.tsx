"use client";

import * as React from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  History,
  Loader2,
  Play,
  RotateCcw,
  Sparkles,
} from "lucide-react";
import {
  applyCleaning,
  previewCleaning,
  undoCleaning,
  type ChangeLogEntry,
  type CleaningActionRequest,
  type CleaningActionType,
  type CleaningPreviewResponse,
  type ColumnProfile,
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

interface CleaningWorkbenchProps {
  sessionId: string;
  tableId: string;
  columns: ColumnProfile[];
  changelog: ChangeLogEntry[];
}

export function CleaningWorkbench({
  sessionId,
  tableId,
  columns,
  changelog,
}: CleaningWorkbenchProps) {
  const queryClient = useQueryClient();

  const [action, setAction] = React.useState<CleaningActionType>("remove_duplicates");
  const [selectedCols, setSelectedCols] = React.useState<string[]>([]);
  const [missingStrategy, setMissingStrategy] = React.useState<
    "drop_rows" | "fill_mean" | "fill_median" | "fill_mode" | "fill_value"
  >("fill_median");
  const [fillValue, setFillValue] = React.useState("");
  const [targetType, setTargetType] = React.useState<
    "integer" | "float" | "datetime" | "category" | "text" | "boolean"
  >("float");
  const [newName, setNewName] = React.useState("");
  const [outlierStrategy, setOutlierStrategy] = React.useState<"cap_iqr" | "remove_iqr">("cap_iqr");

  const [preview, setPreview] = React.useState<CleaningPreviewResponse | null>(null);
  const [isBusy, setIsBusy] = React.useState(false);
  const [errorMsg, setErrorMsg] = React.useState<string | null>(null);
  const [notice, setNotice] = React.useState<string | null>(null);

  const buildPayload = (): CleaningActionRequest => ({
    action,
    columns: selectedCols,
    missing_strategy: missingStrategy,
    fill_value: missingStrategy === "fill_value" ? fillValue : undefined,
    target_type: action === "convert_type" ? targetType : undefined,
    new_name: action === "rename_column" ? newName : undefined,
    outlier_strategy: action === "treat_outliers" ? outlierStrategy : undefined,
  });

  const refreshQueries = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["table-profile", sessionId, tableId] }),
      queryClient.invalidateQueries({ queryKey: ["session-tables", sessionId] }),
    ]);
  };

  const handlePreview = async () => {
    setErrorMsg(null);
    setNotice(null);
    setIsBusy(true);
    try {
      const res = await previewCleaning(sessionId, tableId, buildPayload());
      setPreview(res);
    } catch (err) {
      setPreview(null);
      setErrorMsg(err instanceof Error ? err.message : "Failed to preview cleaning step.");
    } finally {
      setIsBusy(false);
    }
  };

  const handleApply = async () => {
    setErrorMsg(null);
    setNotice(null);
    setIsBusy(true);
    try {
      const res = await applyCleaning(sessionId, tableId, buildPayload());
      setPreview(null);
      setNotice(
        `Applied cleaning step (snapshot v${res.snapshot_version} saved for undo).`
      );
      await refreshQueries();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to apply cleaning step.");
    } finally {
      setIsBusy(false);
    }
  };

  const handleUndo = async () => {
    setErrorMsg(null);
    setNotice(null);
    setIsBusy(true);
    try {
      const res = await undoCleaning(sessionId, tableId);
      setPreview(null);
      setNotice(`Reverted: ${res.reverted_action}`);
      await refreshQueries();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Unable to undo cleaning step.");
    } finally {
      setIsBusy(false);
    }
  };

  const hasUndoableCleaning = changelog.some(
    (entry) => entry.reversible && entry.snapshot_version > 0
  );

  const toggleCol = (name: string) => {
    setPreview(null);
    if (action === "convert_type" || action === "rename_column") {
      setSelectedCols([name]);
    } else {
      setSelectedCols((prev) =>
        prev.includes(name) ? prev.filter((c) => c !== name) : [...prev, name]
      );
    }
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            <CardTitle>Interactive Cleaning Workbench</CardTitle>
          </div>
          <CardDescription>
            Every cleaning step is previewed before changing your processed Parquet copy,
            with snapshot-backed Undo. Original uploads stay untouched.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="clean-action-select" className="text-xs font-medium">
                Cleaning Operation
              </label>
              <select
                id="clean-action-select"
                value={action}
                onChange={(e) => {
                  setAction(e.target.value as CleaningActionType);
                  setSelectedCols([]);
                  setPreview(null);
                  setErrorMsg(null);
                }}
                className="h-9 w-full rounded-lg border border-border bg-background px-3 text-xs"
              >
                <option value="remove_duplicates">Remove Duplicate Rows</option>
                <option value="handle_missing">Handle Missing Values</option>
                <option value="treat_outliers">Treat Numeric Outliers (IQR)</option>
                <option value="convert_type">Convert Column Type</option>
                <option value="rename_column">Rename Column</option>
                <option value="drop_columns">Drop Columns</option>
              </select>
            </div>

            {action === "handle_missing" && (
              <div className="space-y-1.5">
                <label htmlFor="missing-strategy" className="text-xs font-medium">
                  Missing Value Strategy
                </label>
                <select
                  id="missing-strategy"
                  value={missingStrategy}
                  onChange={(e) =>
                    setMissingStrategy(e.target.value as typeof missingStrategy)
                  }
                  className="h-9 w-full rounded-lg border border-border bg-background px-3 text-xs"
                >
                  <option value="drop_rows">Drop rows with missing values</option>
                  <option value="fill_mean">Fill numeric mean</option>
                  <option value="fill_median">Fill numeric median</option>
                  <option value="fill_mode">Fill most frequent (mode)</option>
                  <option value="fill_value">Fill custom value</option>
                </select>
                {missingStrategy === "fill_value" && (
                  <input
                    type="text"
                    placeholder="Custom replacement value"
                    value={fillValue}
                    onChange={(e) => setFillValue(e.target.value)}
                    className="mt-2 h-8 w-full rounded border border-border bg-background px-2.5 text-xs"
                  />
                )}
              </div>
            )}

            {action === "treat_outliers" && (
              <div className="space-y-1.5">
                <label htmlFor="outlier-strategy" className="text-xs font-medium">
                  Outlier Treatment
                </label>
                <select
                  id="outlier-strategy"
                  value={outlierStrategy}
                  onChange={(e) =>
                    setOutlierStrategy(e.target.value as "cap_iqr" | "remove_iqr")
                  }
                  className="h-9 w-full rounded-lg border border-border bg-background px-3 text-xs"
                >
                  <option value="cap_iqr">Cap to IQR fences (Winsorize)</option>
                  <option value="remove_iqr">Remove IQR outlier rows</option>
                </select>
              </div>
            )}

            {action === "convert_type" && (
              <div className="space-y-1.5">
                <label htmlFor="target-type" className="text-xs font-medium">
                  Target Type
                </label>
                <select
                  id="target-type"
                  value={targetType}
                  onChange={(e) => setTargetType(e.target.value as typeof targetType)}
                  className="h-9 w-full rounded-lg border border-border bg-background px-3 text-xs"
                >
                  <option value="integer">Integer</option>
                  <option value="float">Float</option>
                  <option value="datetime">Datetime</option>
                  <option value="category">Category</option>
                  <option value="text">Text</option>
                  <option value="boolean">Boolean</option>
                </select>
              </div>
            )}

            {action === "rename_column" && (
              <div className="space-y-1.5">
                <label htmlFor="new-col-name" className="text-xs font-medium">
                  New Column Name
                </label>
                <input
                  id="new-col-name"
                  type="text"
                  placeholder="Enter replacement name..."
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border bg-background px-3 text-xs"
                />
              </div>
            )}
          </div>

          {/* Column selector */}
          <div className="space-y-2">
            <p className="text-xs font-medium text-muted-foreground">
              {action === "remove_duplicates"
                ? "Target Columns (leave empty to check duplicates across all columns)"
                : "Target Column(s)"}
            </p>
            <div className="flex flex-wrap gap-2">
              {columns.map((col) => {
                const selected = selectedCols.includes(col.name);
                return (
                  <button
                    key={col.name}
                    type="button"
                    onClick={() => toggleCol(col.name)}
                    className={`rounded-md border px-2.5 py-1 text-xs transition-colors ${
                      selected
                        ? "border-primary bg-primary/15 text-primary font-medium"
                        : "border-border bg-background/60 text-muted-foreground hover:text-foreground"
                    }`}
                  >
                    {col.name}
                    {col.missing_count > 0 && ` (${col.missing_count} null)`}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Button type="button" variant="outline" size="sm" disabled={isBusy} onClick={handlePreview}>
              {isBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Eye className="h-3.5 w-3.5" />}
              Preview Impact
            </Button>
            <Button type="button" size="sm" disabled={isBusy} onClick={handleApply}>
              <Play className="h-3.5 w-3.5" />
              Apply Cleaning
            </Button>
          </div>

          {errorMsg && (
            <div role="alert" className="flex items-center gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {notice && (
            <div className="flex items-center gap-2 rounded-lg border border-secondary/40 bg-secondary/10 p-3 text-xs text-secondary">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>{notice}</span>
            </div>
          )}

          {preview && (
            <div className="space-y-3 rounded-xl border border-primary/40 bg-primary/5 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-sm font-medium">{preview.description}</p>
                <div className="flex items-center gap-2 text-xs">
                  <Badge variant="outline">
                    Rows: {preview.rows_before} → {preview.rows_after}
                  </Badge>
                  <Badge variant="secondary">Affected: {preview.rows_affected}</Badge>
                </div>
              </div>
              {preview.warnings.map((w) => (
                <p key={w} className="text-xs text-warning">
                  {w}
                </p>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Reversible Change Log */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <History className="h-4 w-4 text-primary" />
              <CardTitle className="text-base">Reversible Change Log</CardTitle>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!hasUndoableCleaning || isBusy}
              onClick={handleUndo}
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Undo Last Cleaning Step
            </Button>
          </div>
          <CardDescription>
            Audit trail of ingestion normalizations and manual cleaning snapshots.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {changelog.length === 0 ? (
            <p className="text-xs text-muted-foreground">No changes recorded yet.</p>
          ) : (
            <ul className="space-y-2 text-xs">
              {changelog.map((entry) => (
                <li
                  key={entry.entry_id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-background/50 px-3 py-2"
                >
                  <span>{entry.description}</span>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="outline" className="text-[10px]">
                      {entry.action}
                    </Badge>
                    {entry.snapshot_version > 0 && (
                      <Badge variant="secondary" className="font-mono text-[10px]">
                        v{entry.snapshot_version}
                      </Badge>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

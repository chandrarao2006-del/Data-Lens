"use client";

import * as React from "react";
import { Info, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface HowCalculatedPopoverProps {
  title: string;
  calculationDescription: string;
  rowsUsed: number;
  totalRows: number;
  columnsUsed: string[];
  requiredRoles?: string[];
  filtersApplied?: Record<string, unknown>;
}

export function HowCalculatedPopover({
  title,
  calculationDescription,
  rowsUsed,
  totalRows,
  columnsUsed,
  requiredRoles,
  filtersApplied,
}: HowCalculatedPopoverProps) {
  const [open, setOpen] = React.useState(false);

  return (
    <div className="relative inline-block">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="inline-flex items-center gap-1 rounded-md border border-border bg-background/70 px-2 py-0.5 text-[11px] text-muted-foreground hover:border-primary/40 hover:text-foreground transition-colors"
      >
        <Info className="h-3 w-3 text-accent-text" />
        <span>How was this calculated?</span>
      </button>

      {open && (
        <div
          role="dialog"
          aria-label={`Calculation audit for ${title}`}
          className="absolute right-0 top-7 z-30 w-80 rounded-xl border border-border bg-popover p-3.5 text-xs text-popover-foreground shadow-xl"
        >
          <div className="mb-2 flex items-center justify-between gap-2">
            <span className="font-semibold text-foreground">{title}</span>
            <button
              type="button"
              aria-label="Close calculation details"
              onClick={() => setOpen(false)}
              className="rounded p-0.5 text-muted-foreground hover:bg-accent"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          <p className="leading-relaxed text-muted-foreground">
            {calculationDescription}
          </p>

          <div className="mt-3 space-y-2 border-t border-border pt-2.5 text-[11px]">
            <div className="flex justify-between">
              <span className="text-muted-foreground">Rows used</span>
              <span className="font-numeric font-medium">
                {rowsUsed.toLocaleString()} / {totalRows.toLocaleString()}
              </span>
            </div>

            {columnsUsed.length > 0 && (
              <div>
                <span className="text-muted-foreground">Columns used:</span>
                <div className="mt-1 flex flex-wrap gap-1">
                  {columnsUsed.map((c) => (
                    <Badge key={c} variant="outline" className="font-mono text-[10px]">
                      {c}
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            {requiredRoles && requiredRoles.length > 0 && (
              <div>
                <span className="text-muted-foreground">Required roles:</span>
                <div className="mt-1 flex flex-wrap gap-1">
                  {requiredRoles.map((r) => (
                    <Badge key={r} variant="secondary" className="text-[10px]">
                      {r}
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            <div>
              <span className="text-muted-foreground">Filters applied: </span>
              <span className="font-mono text-[10px]">
                {filtersApplied && Object.keys(filtersApplied).length > 0
                  ? JSON.stringify(filtersApplied)
                  : "None"}
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

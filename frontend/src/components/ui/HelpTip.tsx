"use client";

import * as React from "react";
import { HelpCircle } from "lucide-react";

interface HelpTipProps {
  text: string;
  label?: string;
}

export function HelpTip({ text, label = "More info" }: HelpTipProps) {
  const [open, setOpen] = React.useState(false);

  return (
    <span className="relative inline-flex items-center">
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        onBlur={() => setOpen(false)}
        className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-border bg-card text-muted-foreground hover:border-primary hover:text-accent-text transition-colors"
      >
        <HelpCircle className="h-3.5 w-3.5" />
      </button>
      {open && (
        <span
          role="tooltip"
          className="absolute bottom-full left-1/2 z-50 mb-2 w-60 -translate-x-1/2 rounded-xl border border-border bg-card p-3 text-left text-xs font-normal leading-relaxed text-foreground shadow-lg"
        >
          {text}
        </span>
      )}
    </span>
  );
}

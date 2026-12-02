"use client";

import * as React from "react";
import { Sparkles, X } from "lucide-react";
import { Button } from "@/components/ui/button";

const TOUR_STORAGE_KEY = "datalens_guided_tour_v2_done";

const TOUR_STEPS = [
  {
    title: "1. Add your file",
    body: "Start by picking a CSV or Excel file from your computer, or try a practice dataset in one click.",
  },
  {
    title: "2. Check how clean your data is",
    body: "We scan for blank cells, duplicates, and odd formats, and fix them safely if you want.",
  },
  {
    title: "3. See big numbers and charts",
    body: "Your key totals and simple charts appear right away using the names already in your file.",
  },
  {
    title: "4. Ask questions in plain words",
    body: "Type a question like 'What were my total sales?' and get an instant, checked answer.",
  },
  {
    title: "5. Share a PDF report",
    body: "Save a clean, easy-to-read report to share with your team or teacher.",
  },
];

export function GuidedTour() {
  const [visible, setVisible] = React.useState(false);
  const [stepIdx, setStepIdx] = React.useState(0);

  React.useEffect(() => {
    try {
      const done = window.localStorage.getItem(TOUR_STORAGE_KEY);
      if (!done) {
        setVisible(true);
      }
    } catch {
      // Ignore storage errors in restricted contexts
    }
  }, []);

  const dismiss = () => {
    setVisible(false);
    try {
      window.localStorage.setItem(TOUR_STORAGE_KEY, "1");
    } catch {
      // Ignore storage errors
    }
  };

  if (!visible) return null;

  const current = TOUR_STEPS[stepIdx];
  const isLast = stepIdx === TOUR_STEPS.length - 1;

  return (
    <div
      role="dialog"
      aria-label="Quick welcome guide"
      className="fixed bottom-5 right-5 z-50 w-[min(360px,calc(100vw-2rem))] rounded-2xl border border-border bg-card p-5 shadow-xl"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-accent-text">
          <Sparkles className="h-4 w-4" />
          Quick Tour ({stepIdx + 1} of {TOUR_STEPS.length})
        </div>
        <button
          type="button"
          onClick={dismiss}
          aria-label="Skip welcome guide"
          className="rounded-md p-1 text-muted-foreground hover:bg-accent hover:text-foreground"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <h3 className="mt-2 font-display text-base font-bold text-foreground">
        {current.title}
      </h3>
      <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">
        {current.body}
      </p>

      <div className="mt-4 flex items-center justify-between gap-2">
        <button
          type="button"
          onClick={dismiss}
          className="text-xs font-semibold text-muted-foreground hover:text-foreground"
        >
          Skip tour
        </button>
        <div className="flex items-center gap-2">
          {stepIdx > 0 && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
            >
              Back
            </Button>
          )}
          <Button
            type="button"
            size="sm"
            onClick={() => (isLast ? dismiss() : setStepIdx((i) => i + 1))}
          >
            {isLast ? "Got it" : "Next"}
          </Button>
        </div>
      </div>
    </div>
  );
}

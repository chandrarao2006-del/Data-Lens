import { AlertTriangle, CheckCircle2, Info, ShieldCheck } from "lucide-react";
import type { QualityBreakdown } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { HelpTip } from "@/components/ui/HelpTip";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

interface QualityScoreCardProps {
  quality: QualityBreakdown;
}

export function QualityScoreCard({ quality }: QualityScoreCardProps) {
  const gradeVariant =
    quality.grade === "Excellent"
      ? "success"
      : quality.grade === "Good"
        ? "primary"
        : quality.grade === "Fair"
          ? "warning"
          : "destructive";

  const dimensions = [
    {
      label: "Filled-in cells",
      tip: "How many cells have values instead of being blank.",
      score: quality.completeness_score,
      weight: "35%",
    },
    {
      label: "No extra copies",
      tip: "Whether duplicate rows were found.",
      score: quality.uniqueness_score,
      weight: "25%",
    },
    {
      label: "Matching formats",
      tip: "Whether numbers and dates look valid and readable.",
      score: quality.validity_score,
      weight: "25%",
    },
    {
      label: "Steady rules",
      tip: "Whether similar columns stay consistent across rows.",
      score: quality.consistency_score,
      weight: "15%",
    },
  ];

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-success" />
            <CardTitle>How clean is your data?</CardTitle>
            <HelpTip text="A score from 0 to 100 showing blank cells, duplicate rows, and format issues." />
          </div>
          <div className="flex items-center gap-2.5">
            <span className="font-display text-2xl font-bold">
              {quality.overall_score.toFixed(1)}
              <span className="text-xs font-normal text-muted-foreground">/100</span>
            </span>
            <Badge variant={gradeVariant}>{quality.grade}</Badge>
          </div>
        </div>
        <CardDescription>
          We checked empty cells, duplicate rows, and odd values so you know what to fix before making charts.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {dimensions.map((dim) => (
            <div
              key={dim.label}
              className="rounded-xl border border-border bg-background p-3.5"
            >
              <div className="flex items-center justify-between gap-1 text-xs">
                <span className="flex items-center gap-1 font-semibold text-muted-foreground">
                  {dim.label}
                  <HelpTip text={dim.tip} />
                </span>
                <span className="font-numeric font-bold text-foreground">
                  {dim.score.toFixed(1)}%
                </span>
              </div>
              <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className={cn(
                    "h-full rounded-full transition-all",
                    dim.score >= 85
                      ? "bg-success"
                      : dim.score >= 65
                        ? "bg-primary"
                        : "bg-warning"
                  )}
                  style={{ width: `${Math.min(100, Math.max(0, dim.score))}%` }}
                />
              </div>
            </div>
          ))}
        </div>

        {quality.issues.length > 0 ? (
          <div className="space-y-1.5 rounded-xl border border-border bg-background p-3.5">
            <p className="text-xs font-semibold">Things to check ({quality.issues.length})</p>
            <ul className="space-y-1.5 text-xs text-muted-foreground">
              {quality.issues.map((issue, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  {issue.severity === "critical" || issue.severity === "warning" ? (
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" />
                  ) : (
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent-text" />
                  )}
                  <span>{issue.message}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex items-center gap-2 rounded-xl border border-success/35 bg-success/10 p-3 text-xs font-semibold text-success">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span>Your file looks clean and ready to explore.</span>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

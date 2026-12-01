import { AlertTriangle, CheckCircle2, Info, ShieldCheck } from "lucide-react";
import type { QualityBreakdown } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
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
      ? "secondary"
      : quality.grade === "Good"
        ? "primary"
        : quality.grade === "Fair"
          ? "warning"
          : "destructive";

  const dimensions = [
    { label: "Completeness", score: quality.completeness_score, weight: "35%" },
    { label: "Uniqueness", score: quality.uniqueness_score, weight: "25%" },
    { label: "Validity", score: quality.validity_score, weight: "25%" },
    { label: "Consistency", score: quality.consistency_score, weight: "15%" },
  ];

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-secondary" />
            <CardTitle>Data Quality Score</CardTitle>
          </div>
          <div className="flex items-center gap-2.5">
            <span className="font-numeric text-2xl font-semibold">
              {quality.overall_score.toFixed(1)}
              <span className="text-xs font-normal text-muted-foreground">/100</span>
            </span>
            <Badge variant={gradeVariant}>{quality.grade}</Badge>
          </div>
        </div>
        <CardDescription>{quality.formula_description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {dimensions.map((dim) => (
            <div
              key={dim.label}
              className="rounded-lg border border-border bg-background/50 p-3"
            >
              <div className="flex items-center justify-between text-xs">
                <span className="text-muted-foreground">
                  {dim.label} ({dim.weight})
                </span>
                <span className="font-numeric font-semibold">
                  {dim.score.toFixed(1)}%
                </span>
              </div>
              <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className={cn(
                    "h-full rounded-full transition-all",
                    dim.score >= 85
                      ? "bg-secondary"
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
          <div className="space-y-1.5 rounded-lg border border-border bg-background/40 p-3.5">
            <p className="text-xs font-medium">Detected Quality Findings ({quality.issues.length})</p>
            <ul className="space-y-1.5 text-xs text-muted-foreground">
              {quality.issues.map((issue, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  {issue.severity === "critical" || issue.severity === "warning" ? (
                    <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" />
                  ) : (
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
                  )}
                  <span>{issue.message}</span>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex items-center gap-2 rounded-lg border border-secondary/30 bg-secondary/10 px-3.5 py-2.5 text-xs text-secondary">
            <CheckCircle2 className="h-4 w-4" />
            No missing-value, duplicate-row, or outlier issues detected.
          </div>
        )}
      </CardContent>
    </Card>
  );
}

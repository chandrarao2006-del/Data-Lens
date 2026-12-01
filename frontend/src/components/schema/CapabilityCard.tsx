import { CheckCircle2, Lock, Sparkles } from "lucide-react";
import type { CapabilityMatrix, DomainDetection } from "@/lib/api";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

interface CapabilityCardProps {
  capabilities: CapabilityMatrix;
  domain: DomainDetection;
}

export function CapabilityCard({ capabilities, domain }: CapabilityCardProps) {
  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            <CardTitle>What can Data Lens do with this file?</CardTitle>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant={domain.user_overridden ? "primary" : "secondary"}>
              {domain.label} ({Math.round(domain.confidence * 100)}%)
            </Badge>
            <Badge variant={capabilities.tier_1_ready ? "secondary" : "outline"}>
              Tier 1
            </Badge>
            <Badge variant={capabilities.tier_2_ready ? "secondary" : "outline"}>
              Tier 2
            </Badge>
            <Badge variant={capabilities.tier_3_ready ? "secondary" : "outline"}>
              Tier 3
            </Badge>
          </div>
        </div>
        <CardDescription>
          Adaptive capabilities unlocked strictly from your dataset&apos;s detected types
          and semantic roles.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 md:grid-cols-2">
          {capabilities.modules.map((mod) => (
            <div
              key={mod.module_id}
              title={`Requires: ${mod.requires.join(", ")}`}
              className="flex flex-col justify-between rounded-lg border border-border bg-background/50 p-3.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  {mod.enabled ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-secondary" />
                  ) : (
                    <Lock className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                  )}
                  <div>
                    <p className="text-sm font-medium leading-snug">{mod.label}</p>
                    <p className="mt-1 text-xs text-muted-foreground">{mod.reason}</p>
                  </div>
                </div>
                <Badge variant={mod.enabled ? "secondary" : "outline"} className="shrink-0 text-[10px]">
                  {mod.enabled ? "Ready" : "Locked"}
                </Badge>
              </div>
              <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[11px] text-muted-foreground">
                <span className="font-medium">Requires:</span>
                {mod.requires.map((req) => (
                  <Badge key={req} variant="outline" className="text-[10px]">
                    {req}
                  </Badge>
                ))}
              </div>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

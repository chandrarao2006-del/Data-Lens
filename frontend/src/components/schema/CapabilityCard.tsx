"use client";

import * as React from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Lock, Sparkles } from "lucide-react";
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
  const [showTech, setShowTech] = React.useState(false);

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-accent-text" />
            <CardTitle>What can Data Lens do with this file?</CardTitle>
          </div>
          <Badge variant="primary">
            Looks like: {domain.label}
          </Badge>
        </div>
        <CardDescription>
          Features turn on automatically based on the columns inside your spreadsheet.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 md:grid-cols-2">
          {capabilities.modules.map((mod) => (
            <div
              key={mod.module_id}
              className="flex flex-col justify-between rounded-xl border border-border bg-background p-3.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  {mod.enabled ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                  ) : (
                    <Lock className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                  )}
                  <div>
                    <p className="text-sm font-semibold leading-snug">{mod.label}</p>
                    <p className="mt-1 text-xs text-muted-foreground">{mod.reason}</p>
                  </div>
                </div>
                <Badge variant={mod.enabled ? "success" : "outline"} className="shrink-0 text-[11px]">
                  {mod.enabled ? "Ready" : "Needs column"}
                </Badge>
              </div>
            </div>
          ))}
        </div>

        <div>
          <button
            type="button"
            onClick={() => setShowTech((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent-text hover:underline"
          >
            {showTech ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            Technical details (readiness tiers &amp; required roles)
          </button>
          {showTech && (
            <div className="font-tech mt-2 space-y-2 rounded-xl border border-border bg-background p-3 text-xs text-muted-foreground">
              <div className="flex flex-wrap gap-2">
                <Badge variant={capabilities.tier_1_ready ? "success" : "outline"}>Tier 1</Badge>
                <Badge variant={capabilities.tier_2_ready ? "success" : "outline"}>Tier 2</Badge>
                <Badge variant={capabilities.tier_3_ready ? "success" : "outline"}>Tier 3</Badge>
                <span>Domain confidence: {Math.round(domain.confidence * 100)}%</span>
              </div>
              {capabilities.modules.map((mod) => (
                <p key={mod.module_id}>
                  {mod.label}: requires [{mod.requires.join(", ")}]
                </p>
              ))}
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

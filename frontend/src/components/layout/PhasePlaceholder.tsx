import Link from "next/link";
import { ArrowLeft, Wrench } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";

interface PhasePlaceholderProps {
  title: string;
  phase: string;
  description: string;
  requires: string;
}

export function PhasePlaceholder({
  title,
  phase,
  description,
  requires,
}: PhasePlaceholderProps) {
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <Badge variant="outline" className="mb-2">
            Scheduled for {phase}
          </Badge>
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        </div>
        <Link
          href="/app"
          className="inline-flex h-9 items-center gap-2 rounded-md border border-border px-3 text-xs font-medium hover:bg-accent transition-colors"
        >
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Overview
        </Link>
      </div>

      <Card>
        <CardHeader>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-muted text-muted-foreground">
              <Wrench className="h-5 w-5" />
            </div>
            <div>
              <CardTitle>Module in planned build sequence</CardTitle>
              <CardDescription>{description}</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <div className="rounded-lg border border-border bg-background/60 p-4 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">Capability requirement: </span>
            {requires}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

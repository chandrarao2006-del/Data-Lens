import * as React from "react";
import { cn } from "@/lib/utils";

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: "default" | "primary" | "secondary" | "success" | "warning" | "destructive" | "outline";
}

export function Badge({
  className,
  variant = "default",
  ...props
}: BadgeProps) {
  const variants: Record<NonNullable<BadgeProps["variant"]>, string> = {
    default: "bg-muted text-muted-foreground border-transparent",
    primary: "bg-primary/15 text-accent-text border-primary/35",
    secondary: "bg-secondary text-secondary-foreground border-border",
    success: "bg-success/15 text-success border-success/35",
    warning: "bg-warning/15 text-warning border-warning/35",
    destructive: "bg-destructive/15 text-destructive border-destructive/35",
    outline: "bg-card text-foreground border-border",
  };

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold",
        variants[variant],
        className
      )}
      {...props}
    />
  );
}

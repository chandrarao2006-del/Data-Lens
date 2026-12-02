import * as React from "react";
import { cn } from "@/lib/utils";

interface DataLensLogoProps {
  variant?: "full" | "mark" | "mono";
  size?: number;
  showTagline?: boolean;
  className?: string;
}

/**
 * Canonical Data Lens mark derived strictly from frontend/public/datalens-icon.svg.
 * Uses orange (#E8742A) mark + deep brown/light text (or currentColor in mono).
 */
export function DataLensLogo({
  variant = "full",
  size = 34,
  showTagline = false,
  className,
}: DataLensLogoProps) {
  const isMono = variant === "mono";
  const strokeFill = isMono ? "currentColor" : "#E8742A";

  const mark = (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      width={size}
      height={size}
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <circle
        cx="27"
        cy="27"
        r="18"
        stroke={strokeFill}
        strokeWidth="5.5"
        strokeLinecap="round"
      />
      <path
        d="M40.5 40.5L54 54"
        stroke={strokeFill}
        strokeWidth="6.5"
        strokeLinecap="round"
      />
      <rect x="18" y="29" width="4.4" height="8" rx="2.2" fill={strokeFill} />
      <rect x="24.8" y="23.5" width="4.4" height="13.5" rx="2.2" fill={strokeFill} />
      <rect x="31.6" y="17.5" width="4.4" height="19.5" rx="2.2" fill={strokeFill} />
      <path
        d="M52 5C52.9 9.2 54.8 11.1 59 12C54.8 12.9 52.9 14.8 52 19C51.1 14.8 49.2 12.9 45 12C49.2 11.1 51.1 9.2 52 5Z"
        fill={strokeFill}
      />
    </svg>
  );

  if (variant === "mark") {
    return <span className={cn("inline-flex items-center", className)}>{mark}</span>;
  }

  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      {mark}
      <span className="flex flex-col leading-tight">
        <span className="font-display text-base font-bold tracking-tight text-foreground">
          Data Lens
        </span>
        {showTagline && (
          <span className="text-xs font-semibold text-accent-text">
            See your data clearly.
          </span>
        )}
      </span>
    </span>
  );
}

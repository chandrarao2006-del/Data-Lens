"use client";

import * as React from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { Button } from "@/components/ui/button";

function sanitizeCsvString(val: unknown): string {
  if (val === null || val === undefined) return "";
  let s = String(val);
  if (/^\s*[=+\-@\t\r]/.test(s)) {
    s = `'${s}`;
  }
  if (s.includes(",") || s.includes('"') || s.includes("\n")) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export function downloadRowsAsCsv(
  filename: string,
  columns: string[],
  rows: Array<Record<string, unknown>>
): void {
  const header = columns.map(sanitizeCsvString).join(",");
  const lines = rows.map((row) =>
    columns.map((c) => sanitizeCsvString(row[c])).join(",")
  );
  const blob = new Blob([[header, ...lines].join("\n")], {
    type: "text/csv;charset=utf-8",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function downloadChartContainerPng(
  containerEl: HTMLDivElement | null,
  filename: string
): void {
  if (!containerEl) return;
  const svg = containerEl.querySelector("svg");
  if (!svg) return;

  const rect = svg.getBoundingClientRect();
  const width = Math.max(600, Math.round(rect.width || 800));
  const height = Math.max(320, Math.round(rect.height || 360));

  const cloned = svg.cloneNode(true) as SVGSVGElement;
  cloned.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  cloned.setAttribute("width", String(width));
  cloned.setAttribute("height", String(height));

  const svgStr = new XMLSerializer().serializeToString(cloned);
  const svgBlob = new Blob([svgStr], { type: "image/svg+xml;charset=utf-8" });
  const svgUrl = URL.createObjectURL(svgBlob);

  const img = new Image();
  img.onload = () => {
    const canvas = document.createElement("canvas");
    canvas.width = width * 2;
    canvas.height = height * 2;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.scale(2, 2);
      const isDark = document.documentElement.classList.contains("dark");
      ctx.fillStyle = isDark ? "#261B13" : "#FBF5EC";
      ctx.fillRect(0, 0, width, height);
      ctx.drawImage(img, 0, 0, width, height);
      const pngUrl = canvas.toDataURL("image/png");
      const link = document.createElement("a");
      link.href = pngUrl;
      link.download = filename;
      link.click();
    }
    URL.revokeObjectURL(svgUrl);
  };
  img.src = svgUrl;
}

interface ChartExportControlsProps {
  chartRef: React.RefObject<HTMLDivElement | null>;
  baseFilename: string;
  columns: string[];
  rows: Array<Record<string, unknown>>;
}

export function ChartExportControls({
  chartRef,
  baseFilename,
  columns,
  rows,
}: ChartExportControlsProps) {
  return (
    <div className="flex items-center gap-1.5">
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={() => downloadChartContainerPng(chartRef.current, `${baseFilename}.png`)}
      >
        <Download className="h-3.5 w-3.5" />
        PNG
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={() => downloadRowsAsCsv(`${baseFilename}.csv`, columns, rows)}
      >
        <FileSpreadsheet className="h-3.5 w-3.5" />
        CSV
      </Button>
    </div>
  );
}

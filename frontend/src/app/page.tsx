import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  MessageSquareText,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { DataLensLogo } from "@/components/brand/DataLensLogo";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const BENEFITS = [
  {
    icon: Upload,
    title: "Works with any file",
    description:
      "Drop in Excel, CSV, or messy spreadsheets. We tidy up messy columns and blank cells for you.",
  },
  {
    icon: MessageSquareText,
    title: "Answers in plain words",
    description:
      "Ask questions like 'What were my total sales?' and see exact numbers plus simple charts.",
  },
  {
    icon: ShieldCheck,
    title: "Honest math, zero guessing",
    description:
      "Every number is checked from your file, and every chart shows how we calculated it.",
  },
];

const THREE_STEPS = [
  {
    num: "1",
    title: "Add your file",
    text: "Pick a spreadsheet from your device, or try a sample store file.",
  },
  {
    num: "2",
    title: "See what we found",
    text: "View clean summary numbers, charts, and tips on what stood out.",
  },
  {
    num: "3",
    title: "Ask questions",
    text: "Type any question in simple words and download a report to share.",
  },
];

const FAQS = [
  {
    q: "What files can I upload?",
    a: "You can upload CSV, Excel (.xlsx or .xls), text tables, JSON, or ZIP folders up to 25 MB.",
  },
  {
    q: "Do I need to know coding or formulas?",
    a: "No. Just pick your file and click around, or type a question in everyday English.",
  },
  {
    q: "Does it make up fake numbers?",
    a: "Never. Every total and chart is calculated straight from your rows.",
  },
  {
    q: "What happens to my uploaded file?",
    a: "Your file stays in a private temporary workspace just for your browser tab and clears automatically later.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Top Bar */}
      <header className="sticky top-0 z-40 border-b border-border bg-card/90 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-6">
          <Link href="/" className="flex items-center">
            <DataLensLogo variant="full" size={34} showTagline />
          </Link>

          <Link
            href="/app/upload"
            className="inline-flex h-10 items-center gap-2 rounded-xl bg-primary px-5 text-sm font-bold text-primary-foreground shadow-sm hover:bg-primary-hover transition-colors"
          >
            Add your file
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-5xl px-6 pb-14 pt-14 md:pt-20">
        <div className="mx-auto max-w-2xl text-center">
          <h1 className="font-display text-4xl font-bold tracking-tight text-foreground sm:text-5xl">
            See what your spreadsheets are telling you.
          </h1>
          <p className="mt-5 text-lg leading-relaxed text-muted-foreground">
            Upload a file and get plain answers, clean charts, and clear reports in seconds.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3.5">
            <Link
              href="/app/upload"
              className="inline-flex h-12 items-center gap-2 rounded-xl bg-primary px-7 text-base font-bold text-primary-foreground shadow-sm hover:bg-primary-hover transition-colors"
            >
              Add your file
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/app"
              className="inline-flex h-12 items-center gap-2 rounded-xl border border-border bg-card px-6 text-base font-semibold text-foreground hover:bg-accent transition-colors"
            >
              Open Workspace
            </Link>
          </div>
        </div>

        {/* Sample Preview Snapshot */}
        <div className="mt-12 rounded-2xl border border-border bg-card p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-4">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-accent-text">
                Example Preview
              </p>
              <h2 className="font-display text-lg font-bold">Retail Sales (sample data)</h2>
            </div>
            <Badge variant="outline">Sample look at what you get</Badge>
          </div>
          <div className="mt-5 grid gap-4 sm:grid-cols-3">
            <div className="rounded-xl border border-border bg-background p-4">
              <p className="text-xs font-semibold text-muted-foreground">Total Sales</p>
              <p className="mt-1 font-display text-2xl font-bold text-foreground">$1,273,503</p>
              <p className="mt-1 text-xs text-muted-foreground">Up 12% vs previous month</p>
            </div>
            <div className="rounded-xl border border-border bg-background p-4">
              <p className="text-xs font-semibold text-muted-foreground">How Clean Is Your Data?</p>
              <p className="mt-1 font-display text-2xl font-bold text-success">96 / 100</p>
              <p className="mt-1 text-xs text-muted-foreground">Almost no missing cells</p>
            </div>
            <div className="rounded-xl border border-border bg-background p-4">
              <p className="text-xs font-semibold text-muted-foreground">Top Category</p>
              <p className="mt-1 font-display text-2xl font-bold text-accent-text">Technology</p>
              <p className="mt-1 text-xs text-muted-foreground">Biggest share of sales</p>
            </div>
          </div>
          <div className="mt-4 flex items-center gap-2 rounded-xl border border-border bg-background px-4 py-3 text-sm text-muted-foreground">
            <BarChart3 className="h-4 w-4 shrink-0 text-accent-text" />
            <span>
              Plain answer example: <strong className="text-foreground">Sales grew 12% in the newest month compared with the month before.</strong>
            </span>
          </div>
        </div>
      </section>

      {/* Three Benefits */}
      <section className="mx-auto max-w-5xl px-6 py-10">
        <div className="grid gap-5 md:grid-cols-3">
          {BENEFITS.map((item) => {
            const Icon = item.icon;
            return (
              <Card key={item.title}>
                <CardHeader>
                  <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-xl bg-primary/15 text-accent-text">
                    <Icon className="h-5 w-5" />
                  </div>
                  <CardTitle className="text-lg">{item.title}</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="text-sm leading-relaxed text-muted-foreground">
                    {item.description}
                  </p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </section>

      {/* 3-Step Guide */}
      <section className="mx-auto max-w-5xl px-6 py-10">
        <div className="rounded-2xl border border-border bg-card p-6 md:p-8">
          <h2 className="font-display text-2xl font-bold">How it works in 3 simple steps</h2>
          <div className="mt-6 grid gap-5 md:grid-cols-3">
            {THREE_STEPS.map((s) => (
              <div key={s.num} className="rounded-xl border border-border bg-background p-5">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary font-display text-sm font-bold text-primary-foreground">
                  {s.num}
                </div>
                <h3 className="mt-3 font-display text-base font-bold">{s.title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{s.text}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Short FAQ */}
      <section className="mx-auto max-w-5xl px-6 pb-20 pt-6">
        <h2 className="font-display text-2xl font-bold">Common Questions</h2>
        <div className="mt-5 grid gap-4 md:grid-cols-2">
          {FAQS.map((item) => (
            <Card key={item.q}>
              <CardHeader className="pb-2">
                <CardTitle className="text-base">{item.q}</CardTitle>
              </CardHeader>
              <CardContent>
                <p className="text-sm leading-relaxed text-muted-foreground">{item.a}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </section>
    </div>
  );
}

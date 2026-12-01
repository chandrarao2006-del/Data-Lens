import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  BrainCircuit,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  GitBranch,
  Layers,
  Lock,
  Sparkles,
  TrendingUp,
  Upload,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

const FEATURES = [
  {
    icon: Upload,
    title: "Universal File Ingestion",
    description:
      "Drop CSV, TSV, Excel (multi-sheet), JSON, Parquet, or ZIP archives. Handles messy headers, European decimals, and mixed date formats automatically.",
  },
  {
    icon: Layers,
    title: "Domain-Agnostic Intelligence",
    description:
      "Infers physical types, semantic roles, and dataset domain—Sales, HR, Finance, Healthcare, Logistics, or Generic—without hardcoded column names.",
  },
  {
    icon: GitBranch,
    title: "Safe Multi-Table Joins",
    description:
      "Detects candidate keys, table grain, and 1:N cardinality with exact DuckDB checks. Pre-aggregates many-side tables so metrics are never inflated.",
  },
  {
    icon: Sparkles,
    title: "Ask Data Lens (AI + Built-in)",
    description:
      "Questions translate into validated query plans executed by DuckDB and Pandas. Works offline in Built-in mode or with Gemini AI narration.",
  },
  {
    icon: TrendingUp,
    title: "Verified Forecasting & ML",
    description:
      "Chronological rolling-origin evaluation across 5 models, RFM & cohort matrices, silhouette K-Means clustering, and leakage-checked baselines.",
  },
  {
    icon: Lock,
    title: "Privacy-First Ephemeral Sessions",
    description:
      "Unguessable httpOnly session cookies isolate every upload in temporary Parquet storage. Raw uploads stay immutable and auto-expire.",
  },
];

const STEPS = [
  {
    step: "01",
    title: "Upload",
    detail: "Drop one or multiple files in CSV, Excel, JSON, Parquet, or ZIP.",
  },
  {
    step: "02",
    title: "Discover",
    detail: "Auto-profile quality, confirm types/roles, and unlock adaptive modules.",
  },
  {
    step: "03",
    title: "Ask",
    detail: "Explore interactive dashboards or ask plain-English analytical questions.",
  },
  {
    step: "04",
    title: "Predict & Decide",
    detail: "Forecast future periods, segment entities, and export executive PDF reports.",
  },
];

const FORMATS = [
  "CSV",
  "TSV / TXT",
  "XLSX / XLS / XLSM",
  "JSON (Nested)",
  "Apache Parquet",
  "ZIP Archives",
];

const FAQS = [
  {
    q: "Does Data Lens only work for e-commerce datasets?",
    a: "No. Data Lens adapts dynamically to any tabular dataset—HR, finance, healthcare, operations, surveys, sensors, or custom tables—using your column labels.",
  },
  {
    q: "Does the AI model invent or hallucinate numbers?",
    a: "Never. Python (DuckDB and Pandas) computes every metric deterministically. The LLM only generates structured query plans validated against your schema and narrates verified outputs.",
  },
  {
    q: "Do I need an AI API key to use Data Lens?",
    a: "No. Every dashboard, quality check, insight rule, forecast, and a built-in rule-based Q&A engine work out of the box with zero API keys.",
  },
  {
    q: "How is my uploaded data stored?",
    a: "Uploads live in isolated, session-scoped temporary Parquet storage protected by an httpOnly cookie and are deleted automatically when your session expires unless you opt in to save.",
  },
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* Navigation */}
      <header className="sticky top-0 z-40 border-b border-border/80 bg-background/80 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-6">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-primary-foreground">
              DL
            </div>
            <span className="text-base font-semibold tracking-tight">Data Lens</span>
          </Link>

          <nav className="hidden items-center gap-6 text-sm text-muted-foreground md:flex">
            <a href="#features" className="hover:text-foreground transition-colors">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-foreground transition-colors">
              How It Works
            </a>
            <a href="#formats" className="hover:text-foreground transition-colors">
              Formats
            </a>
            <a href="#faq" className="hover:text-foreground transition-colors">
              FAQ
            </a>
          </nav>

          <Link
            href="/app"
            className="inline-flex h-9 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground shadow-sm hover:bg-primary/90 transition-colors"
          >
            Open Workspace
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </header>

      {/* Hero */}
      <section className="mx-auto max-w-6xl px-6 pb-20 pt-20 md:pt-28">
        <div className="mx-auto max-w-3xl text-center">
          <Badge variant="primary" className="mb-5">
            <BrainCircuit className="h-3.5 w-3.5" />
            Universal Business Intelligence Platform
          </Badge>
          <h1 className="text-4xl font-semibold tracking-tight text-foreground sm:text-5xl md:text-6xl">
            Turn Your Data Into Intelligent Decisions.
          </h1>
          <p className="mt-6 text-base leading-relaxed text-muted-foreground sm:text-lg">
            Upload your business data, discover hidden patterns, explore interactive
            dashboards and get intelligent answers to your business questions.
          </p>
          <div className="mt-9 flex flex-wrap items-center justify-center gap-3.5">
            <Link
              href="/app/upload"
              className="inline-flex h-11 items-center gap-2 rounded-lg bg-primary px-6 text-sm font-medium text-primary-foreground shadow-sm hover:bg-primary/90 transition-colors"
            >
              Start Analysing
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/app"
              className="inline-flex h-11 items-center gap-2 rounded-lg border border-border bg-card px-6 text-sm font-medium text-foreground hover:bg-accent transition-colors"
            >
              Explore Workspace
            </Link>
          </div>
          <p className="mt-4 text-xs text-muted-foreground">
            Your Data. Your Questions. Intelligent Insights.
          </p>
        </div>

        {/* Product Preview (explicitly labeled Demo data) */}
        <div className="mt-16 rounded-2xl border border-border bg-card p-5 shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-4">
            <div className="flex items-center gap-2">
              <span className="h-2.5 w-2.5 rounded-full bg-destructive/70" />
              <span className="h-2.5 w-2.5 rounded-full bg-warning/70" />
              <span className="h-2.5 w-2.5 rounded-full bg-secondary/80" />
              <span className="ml-2 font-mono text-xs text-muted-foreground">
                datalens / workspace / adaptive-preview
              </span>
            </div>
            <Badge variant="warning">Demo data — illustrative preview</Badge>
          </div>

          <div className="mt-5 grid gap-4 md:grid-cols-4">
            <div className="rounded-lg border border-border bg-background/70 p-4">
              <p className="text-xs text-muted-foreground">Data Quality Score (Demo)</p>
              <p className="font-numeric mt-2 text-2xl font-semibold text-secondary">94.6%</p>
              <p className="mt-1 text-xs text-muted-foreground">4 weighted dimensions</p>
            </div>
            <div className="rounded-lg border border-border bg-background/70 p-4">
              <p className="text-xs text-muted-foreground">Detected Schema (Demo)</p>
              <p className="font-numeric mt-2 text-2xl font-semibold">14 cols</p>
              <p className="mt-1 text-xs text-muted-foreground">Tier 1 · Tier 2 · Tier 3</p>
            </div>
            <div className="rounded-lg border border-border bg-background/70 p-4">
              <p className="text-xs text-muted-foreground">Query Engine</p>
              <p className="font-numeric mt-2 text-2xl font-semibold text-primary">DuckDB</p>
              <p className="mt-1 text-xs text-muted-foreground">Deterministic computation</p>
            </div>
            <div className="rounded-lg border border-border bg-background/70 p-4">
              <p className="text-xs text-muted-foreground">Assistant Guard</p>
              <p className="font-numeric mt-2 text-2xl font-semibold">Auditable</p>
              <p className="mt-1 text-xs text-muted-foreground">Validated QueryPlan JSON</p>
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="border-t border-border bg-card/30 py-20">
        <div className="mx-auto max-w-6xl px-6">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
              Built for accuracy before aesthetics
            </h2>
            <p className="mt-3 text-sm text-muted-foreground sm:text-base">
              Every insight, chart, and answer traces back to verified calculations on
              your actual columns.
            </p>
          </div>
          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feat) => {
              const Icon = feat.icon;
              return (
                <Card key={feat.title} className="bg-card/80">
                  <CardHeader>
                    <div className="mb-2 flex h-9 w-9 items-center justify-center rounded-lg bg-primary/15 text-primary">
                      <Icon className="h-4 w-4" />
                    </div>
                    <CardTitle>{feat.title}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="text-sm leading-relaxed text-muted-foreground">
                      {feat.description}
                    </p>
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section id="how-it-works" className="border-t border-border py-20">
        <div className="mx-auto max-w-6xl px-6">
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            How Data Lens Works
          </h2>
          <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((item) => (
              <div
                key={item.step}
                className="rounded-xl border border-border bg-card p-5"
              >
                <span className="font-numeric text-xs font-semibold text-primary">
                  STEP {item.step}
                </span>
                <h3 className="mt-2 text-lg font-semibold">{item.title}</h3>
                <p className="mt-2 text-sm text-muted-foreground">{item.detail}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Supported Formats */}
      <section id="formats" className="border-t border-border bg-card/30 py-16">
        <div className="mx-auto max-w-6xl px-6">
          <div className="flex flex-col justify-between gap-6 md:flex-row md:items-center">
            <div>
              <h2 className="text-xl font-semibold tracking-tight sm:text-2xl">
                Supported Formats
              </h2>
              <p className="mt-1.5 text-sm text-muted-foreground">
                Magic-byte validated ingestion for single files, multi-sheet workbooks,
                and multi-table archives.
              </p>
            </div>
            <div className="flex flex-wrap gap-2.5">
              {FORMATS.map((fmt) => (
                <Badge key={fmt} variant="outline" className="px-3 py-1 text-xs">
                  <FileSpreadsheet className="h-3.5 w-3.5 text-secondary" />
                  {fmt}
                </Badge>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="border-t border-border py-20">
        <div className="mx-auto max-w-4xl px-6">
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
            Frequently Asked Questions
          </h2>
          <div className="mt-8 grid gap-4">
            {FAQS.map((item) => (
              <div
                key={item.q}
                className="rounded-xl border border-border bg-card p-5"
              >
                <h3 className="flex items-start gap-2.5 text-sm font-semibold sm:text-base">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-secondary" />
                  {item.q}
                </h3>
                <p className="mt-2 pl-6 text-sm leading-relaxed text-muted-foreground">
                  {item.a}
                </p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-border py-10">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 text-xs text-muted-foreground sm:flex-row">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-primary" />
            <span>Data Lens — Universal Edition</span>
          </div>
          <div className="flex items-center gap-5">
            <span className="flex items-center gap-1.5">
              <BarChart3 className="h-3.5 w-3.5" />
              Level 1 Instant Upload Analysis
            </span>
            <Link href="/app" className="text-foreground hover:text-primary transition-colors">
              Launch App
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}

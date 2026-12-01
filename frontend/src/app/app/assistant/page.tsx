"use client";

import * as React from "react";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AlertCircle,
  Bot,
  ChevronDown,
  ChevronUp,
  Database,
  FileUp,
  Loader2,
  Lock,
  MessageSquarePlus,
  Send,
  Sparkles,
  Terminal,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  askAssistant,
  getAssistantSuggestions,
  getSessionTables,
  type AskResponse,
} from "@/lib/api";
import { useSessionStore } from "@/store/sessionStore";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { HowCalculatedPopover } from "@/components/analytics/HowCalculatedPopover";

interface ChatEntry {
  id: string;
  question: string;
  response?: AskResponse;
  error?: string;
}

export default function AssistantPage() {
  const { sessionId, activeTableId, setActiveTableId } = useSessionStore();

  const { data: tablesResp, isLoading: tablesLoading } = useQuery({
    queryKey: ["session-tables", sessionId],
    queryFn: () => getSessionTables(sessionId!),
    enabled: Boolean(sessionId),
  });
  const tables = React.useMemo(() => tablesResp?.tables ?? [], [tablesResp]);

  const effectiveTableId =
    activeTableId && tables.some((t) => t.table_id === activeTableId)
      ? activeTableId
      : tables[0]?.table_id ?? null;

  const { data: sugData, isLoading: sugLoading } = useQuery({
    queryKey: ["assistant-suggestions", sessionId, effectiveTableId],
    queryFn: () => getAssistantSuggestions(sessionId!, effectiveTableId!),
    enabled: Boolean(sessionId && effectiveTableId),
  });

  const [inputValue, setInputValue] = React.useState("");
  const [conversationId, setConversationId] = React.useState<string | null>(null);
  const [entries, setEntries] = React.useState<ChatEntry[]>([]);
  const [expandedCalc, setExpandedCalc] = React.useState<Record<string, boolean>>({});

  React.useEffect(() => {
    setConversationId(null);
    setEntries([]);
    setExpandedCalc({});
  }, [effectiveTableId]);

  const askMut = useMutation({
    mutationFn: (question: string) =>
      askAssistant(sessionId!, effectiveTableId!, {
        question,
        conversation_id: conversationId,
      }),
    onSuccess: (resp) => {
      setConversationId(resp.conversation_id);
      setEntries((prev) =>
        prev.map((item) =>
          item.id === pendingIdRef.current
            ? { ...item, response: resp }
            : item
        )
      );
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : "Failed to run assistant query.";
      setEntries((prev) =>
        prev.map((item) =>
          item.id === pendingIdRef.current ? { ...item, error: msg } : item
        )
      );
    },
  });

  const pendingIdRef = React.useRef<string>("");

  const handleSubmit = (rawQuestion?: string) => {
    const q = (rawQuestion ?? inputValue).trim();
    if (!q || !sessionId || !effectiveTableId || askMut.isPending) return;
    const entryId = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    pendingIdRef.current = entryId;
    setEntries((prev) => [...prev, { id: entryId, question: q }]);
    if (!rawQuestion) setInputValue("");
    askMut.mutate(q);
  };

  if (!sessionId || (!tablesLoading && tables.length === 0)) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Bot className="h-5 w-5 text-indigo-400" />
            Ask Data Lens
          </CardTitle>
          <CardDescription>
            Upload a dataset first to ask natural-language questions backed by DuckDB.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/app/upload">
            <Button type="button">
              <FileUp className="h-4 w-4" />
              Upload Dataset
            </Button>
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={sugData?.mode === "gemini" ? "primary" : "secondary"}>
              <Sparkles className="mr-1 h-3 w-3" />
              {sugData?.ai_label ?? "Built-in mode"}
            </Badge>
            <Badge variant="outline">sqlglot Read-Only Guard</Badge>
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight">Ask Data Lens</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Natural-language queries compile to validated DuckDB SQL against your active schema.
            Numbers are computed deterministically by Python, never guessed.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {tables.length > 0 && (
            <div className="flex items-center gap-2 rounded-lg border border-border bg-card px-3 py-1.5">
              <Database className="h-4 w-4 text-muted-foreground" />
              <select
                aria-label="Select active table"
                value={effectiveTableId ?? ""}
                onChange={(e) => setActiveTableId(e.target.value)}
                className="bg-transparent text-sm font-medium focus:outline-none"
              >
                {tables.map((t) => (
                  <option key={t.table_id} value={t.table_id} className="bg-background">
                    {t.display_name} ({t.row_count.toLocaleString()} rows)
                  </option>
                ))}
              </select>
            </div>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setConversationId(null);
              setEntries([]);
              setExpandedCalc({});
            }}
          >
            <MessageSquarePlus className="h-4 w-4" />
            New Chat
          </Button>
        </div>
      </div>

      {/* Schema-generated suggested questions */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-semibold">Suggested Questions for Your Schema</CardTitle>
          <CardDescription>
            Generated from your dataset&apos;s own column names and detected semantic roles.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {sugLoading ? (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
              Generating schema-aware prompts...
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              {(sugData?.suggestions ?? []).map((item) => (
                <Button
                  key={item.question}
                  type="button"
                  variant="outline"
                  size="sm"
                  className="h-auto whitespace-normal py-1.5 text-left text-xs"
                  onClick={() => handleSubmit(item.question)}
                  disabled={askMut.isPending}
                >
                  {item.question}
                </Button>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Conversation messages */}
      <div className="space-y-4">
        {entries.length === 0 && (
          <Card className="border-dashed">
            <CardContent className="py-10 text-center text-sm text-muted-foreground">
              Click a suggested question above or type your own question below (supports follow-ups like
              &ldquo;what about by ...&rdquo;).
            </CardContent>
          </Card>
        )}

        {entries.map((entry) => {
          const resp = entry.response;
          const isExpanded = Boolean(expandedCalc[entry.id]);

          return (
            <Card key={entry.id}>
              <CardHeader className="border-b border-border/60 pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base font-semibold">
                    &ldquo;{entry.question}&rdquo;
                  </CardTitle>
                  {resp && (
                    <div className="flex items-center gap-2">
                      <Badge variant={resp.mode === "gemini" ? "primary" : "secondary"}>
                        {resp.ai_label}
                      </Badge>
                      <HowCalculatedPopover
                        title="Ask Data Lens Query"
                        calculationDescription={resp.meta.calculation_description}
                        rowsUsed={resp.meta.rows_used}
                        totalRows={resp.meta.total_rows}
                        columnsUsed={resp.meta.columns_used}
                        requiredRoles={resp.required_roles}
                        filtersApplied={resp.meta.filters_applied}
                      />
                    </div>
                  )}
                </div>
              </CardHeader>

              <CardContent className="space-y-4 pt-4">
                {!resp && !entry.error && (
                  <div className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
                    Validating QueryPlan and executing DuckDB query...
                  </div>
                )}

                {entry.error && (
                  <div className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-400">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{entry.error}</span>
                  </div>
                )}

                {resp && !resp.available && (
                  <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-300">
                    <Lock className="mt-0.5 h-4 w-4 shrink-0" />
                    <div>
                      <p className="font-medium">{resp.unavailable_reason ?? resp.answer}</p>
                      {resp.required_roles.length > 0 && (
                        <p className="mt-1 text-xs">
                          Requires: {resp.required_roles.join(", ")}
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {resp && resp.available && (
                  <>
                    <p className="text-sm leading-relaxed">{resp.answer}</p>

                    {/* Inline chart when applicable */}
                    {resp.rows.length > 0 &&
                      (resp.chart_type === "bar" || resp.chart_type === "line") &&
                      resp.columns.length >= 2 && (
                        <AssistantInlineChart
                          chartType={resp.chart_type}
                          columns={resp.columns}
                          rows={resp.rows}
                        />
                      )}

                    {/* Result table */}
                    {resp.rows.length > 0 && resp.columns.length > 0 && (
                      <div className="overflow-x-auto rounded-lg border border-border">
                        <table className="w-full text-left text-xs">
                          <thead className="border-b border-border bg-muted/50 text-muted-foreground">
                            <tr>
                              {resp.columns.map((col) => (
                                <th key={col} className="px-3 py-2 font-medium">
                                  {col}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border/60">
                            {resp.rows.slice(0, 50).map((row, rIdx) => (
                              <tr key={rIdx} className="hover:bg-muted/20">
                                {resp.columns.map((col) => {
                                  const raw = row[col];
                                  const formatted =
                                    typeof raw === "number"
                                      ? Number.isInteger(raw)
                                        ? raw.toLocaleString()
                                        : raw.toLocaleString(undefined, { maximumFractionDigits: 4 })
                                      : String(raw ?? "");
                                  return (
                                    <td key={col} className="px-3 py-2">
                                      {formatted}
                                    </td>
                                  );
                                })}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {/* Expandable "How this was calculated" SQL + QueryPlan drawer */}
                    <div className="rounded-lg border border-border/80 bg-muted/20">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedCalc((prev) => ({
                            ...prev,
                            [entry.id]: !isExpanded,
                          }))
                        }
                        className="flex w-full items-center justify-between px-3 py-2 text-xs font-medium text-muted-foreground hover:text-foreground"
                      >
                        <span className="flex items-center gap-1.5">
                          <Terminal className="h-3.5 w-3.5" />
                          How this was calculated (SQL &amp; QueryPlan)
                        </span>
                        {isExpanded ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                      {isExpanded && (
                        <div className="space-y-2 border-t border-border/70 p-3 text-xs">
                          <div>
                            <span className="font-semibold text-muted-foreground">SQL Executed:</span>
                            <pre className="mt-1 overflow-x-auto rounded bg-background/80 p-2 font-mono text-[11px]">
                              {resp.sql_executed}
                            </pre>
                          </div>
                          <div>
                            <span className="font-semibold text-muted-foreground">Validated QueryPlan:</span>
                            <pre className="mt-1 overflow-x-auto rounded bg-background/80 p-2 font-mono text-[11px]">
                              {JSON.stringify(resp.query_plan, null, 2)}
                            </pre>
                          </div>
                        </div>
                      )}
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          );
        })}
      </div>

      {/* Question Input Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSubmit();
        }}
        className="flex items-center gap-2 rounded-xl border border-border bg-card/95 p-2 shadow-lg"
      >
        <input
          type="text"
          aria-label="Ask a question about your data"
          placeholder="Ask about totals, top segments, trends over time, Pareto 80/20, or follow up..."
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          className="flex-1 bg-transparent px-3 py-2 text-sm focus:outline-none"
        />
        <Button type="submit" disabled={!inputValue.trim() || askMut.isPending}>
          {askMut.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <Send className="h-4 w-4" />
          )}
          Ask
        </Button>
      </form>
    </div>
  );
}

function AssistantInlineChart({
  chartType,
  columns,
  rows,
}: {
  chartType: "bar" | "line";
  columns: string[];
  rows: Record<string, unknown>[];
}) {
  const labelKey = columns[0];
  const numericKey =
    columns.find((col, idx) => idx > 0 && typeof rows[0]?.[col] === "number") ?? columns[1];

  const chartData = rows.slice(0, 20).map((r) => ({
    label: String(r[labelKey] ?? ""),
    value: Number(r[numericKey] ?? 0),
  }));

  return (
    <div className="h-64 w-full rounded-lg border border-border/70 bg-background/40 p-3">
      <ResponsiveContainer width="100%" height="100%">
        {chartType === "line" ? (
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" />
            <XAxis dataKey="label" tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} />
            <Tooltip />
            <Line
              type="monotone"
              dataKey="value"
              name={numericKey}
              stroke="#6366f1"
              strokeWidth={2}
              dot={{ r: 3 }}
            />
          </LineChart>
        ) : (
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.2)" />
            <XAxis dataKey="label" tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} />
            <Tooltip />
            <Bar dataKey="value" name={numericKey} fill="#6366f1" radius={[4, 4, 0, 0]} />
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}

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
  Info,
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
  getAssistantStatus,
  getAssistantSuggestions,
  getSessionTables,
  type AskResponse,
} from "@/lib/api";
import { DESIGN_TOKENS } from "@/lib/tokens";
import { useSessionStore } from "@/store/sessionStore";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { HelpTip } from "@/components/ui/HelpTip";
import { describeAssistantReason } from "@/components/layout/Topbar";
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

  const { data: assistantStatus } = useQuery({
    queryKey: ["assistant-status"],
    queryFn: getAssistantStatus,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
    retry: 1,
  });

  const [inputValue, setInputValue] = React.useState("");
  const [conversationId, setConversationId] = React.useState<string | null>(null);
  const [entries, setEntries] = React.useState<ChatEntry[]>([]);
  const [expandedCalc, setExpandedCalc] = React.useState<Record<string, boolean>>({});
  const pendingIdRef = React.useRef<string>("");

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
          item.id === pendingIdRef.current ? { ...item, response: resp } : item
        )
      );
    },
    onError: (err) => {
      const msg = err instanceof Error ? err.message : "Could not answer that question right now.";
      setEntries((prev) =>
        prev.map((item) =>
          item.id === pendingIdRef.current ? { ...item, error: msg } : item
        )
      );
    },
  });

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
            <Bot className="h-5 w-5 text-accent-text" />
            Ask Questions
          </CardTitle>
          <CardDescription>
            Add a file first so you can ask questions about your numbers.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Link href="/app/upload">
            <Button type="button">
              <FileUp className="h-4 w-4" />
              Add your file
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
          <div className="mb-2 flex flex-wrap items-center gap-1.5">
            <Badge variant={assistantStatus?.mode === "ai" ? "primary" : "secondary"}>
              <Sparkles className="h-3 w-3" />
              {assistantStatus?.mode === "ai" ? "AI Mode" : "Basic mode"}
            </Badge>
            {assistantStatus && assistantStatus.mode !== "ai" && (
              <HelpTip
                text={describeAssistantReason(assistantStatus.reason, assistantStatus.model)}
              />
            )}
          </div>
          <h1 className="font-display text-2xl font-bold tracking-tight">Ask Questions</h1>
          <p className="mt-1 text-base text-muted-foreground">
            Ask any question in plain words and get exact numbers calculated straight from your file.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {tables.length > 0 && (
            <div className="flex items-center gap-2 rounded-xl border border-border bg-card px-3 py-1.5">
              <Database className="h-4 w-4 text-muted-foreground" />
              <select
                aria-label="Choose a file"
                value={effectiveTableId ?? ""}
                onChange={(e) => setActiveTableId(e.target.value)}
                className="bg-transparent text-sm font-semibold focus:outline-none"
              >
                {tables.map((t) => (
                  <option key={t.table_id} value={t.table_id} className="bg-card">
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

      {/* Suggested Questions */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-bold">Try asking one of these</CardTitle>
          <CardDescription>
            Click any question below, or type your own question at the bottom.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {sugLoading ? (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-accent-text" />
              Writing starter questions for your file...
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

      {/* Conversation */}
      <div className="space-y-4">
        {entries.length === 0 && (
          <Card className="border-dashed">
            <CardContent className="py-10 text-center text-sm text-muted-foreground">
              Pick a starter question above or type your own below, such as &ldquo;total sales&rdquo;
              or &ldquo;what about by region&rdquo;.
            </CardContent>
          </Card>
        )}

        {entries.map((entry) => {
          const resp = entry.response;
          const isExpanded = Boolean(expandedCalc[entry.id]);

          return (
            <Card key={entry.id}>
              <CardHeader className="border-b border-border pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base font-bold">
                    &ldquo;{entry.question}&rdquo;
                  </CardTitle>
                  {resp && (
                    <div className="flex items-center gap-2">
                      <Badge variant={resp.mode === "gemini" ? "primary" : "secondary"}>
                        {resp.mode === "gemini" ? "AI Mode" : "Basic mode"}
                      </Badge>
                      <HowCalculatedPopover
                        title="How we got this answer"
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
                    <Loader2 className="h-4 w-4 animate-spin text-accent-text" />
                    Checking your file for the answer...
                  </div>
                )}

                {entry.error && (
                  <div className="flex items-start gap-2 rounded-xl border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                    <span>{entry.error}</span>
                  </div>
                )}

                {resp?.fallback_notice && (
                  <div className="flex items-center gap-2 rounded-xl border border-warning/40 bg-warning/10 p-3 text-xs text-warning">
                    <Info className="h-4 w-4 shrink-0" />
                    <span>{resp.fallback_notice}</span>
                  </div>
                )}

                {resp && !resp.available && (
                  <div className="flex items-start gap-2 rounded-xl border border-warning/40 bg-warning/10 p-3.5 text-sm text-foreground">
                    <Lock className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
                    <div>
                      <p className="font-semibold">{resp.unavailable_reason ?? resp.answer}</p>
                      {resp.alternative_columns && resp.alternative_columns.length > 0 && (
                        <p className="mt-1 text-xs text-muted-foreground">
                          Columns you can ask about: {resp.alternative_columns.join(", ")}
                        </p>
                      )}
                      {resp.required_roles.length > 0 && (
                        <p className="mt-1 text-xs text-muted-foreground">
                          Needs: {resp.required_roles.join(", ")}
                        </p>
                      )}
                    </div>
                  </div>
                )}

                {resp && resp.available && (
                  <>
                    <p className="text-base leading-relaxed text-foreground">{resp.answer}</p>

                    {resp.alternative_columns && resp.alternative_columns.length > 0 && resp.matched_note && (
                      <p className="text-xs text-muted-foreground">
                        Other number columns in your file: {resp.alternative_columns.join(", ")}
                      </p>
                    )}

                    {resp.rows.length > 0 &&
                      (resp.chart_type === "bar" || resp.chart_type === "line") &&
                      resp.columns.length >= 2 && (
                        <AssistantInlineChart
                          chartType={resp.chart_type}
                          columns={resp.columns}
                          rows={resp.rows}
                        />
                      )}

                    {resp.rows.length > 0 && resp.columns.length > 0 && (
                      <div className="overflow-x-auto rounded-xl border border-border">
                        <table className="w-full text-left text-xs">
                          <thead className="border-b border-border bg-muted/60 text-muted-foreground">
                            <tr>
                              {resp.columns.map((col) => (
                                <th key={col} className="px-3 py-2 font-semibold">
                                  {col}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border">
                            {resp.rows.slice(0, 50).map((row, rIdx) => (
                              <tr key={rIdx} className="hover:bg-accent/40">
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

                    <div className="rounded-xl border border-border bg-background">
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedCalc((prev) => ({
                            ...prev,
                            [entry.id]: !isExpanded,
                          }))
                        }
                        className="flex w-full items-center justify-between px-3 py-2 text-xs font-semibold text-accent-text hover:underline"
                      >
                        <span className="flex items-center gap-1.5">
                          <Terminal className="h-3.5 w-3.5" />
                          Technical details (SQL &amp; QueryPlan)
                        </span>
                        {isExpanded ? (
                          <ChevronUp className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronDown className="h-3.5 w-3.5" />
                        )}
                      </button>
                      {isExpanded && (
                        <div className="font-tech space-y-2 border-t border-border p-3 text-xs">
                          <div>
                            <span className="font-semibold text-muted-foreground">SQL Executed:</span>
                            <pre className="mt-1 overflow-x-auto rounded bg-card p-2 text-[11px]">
                              {resp.sql_executed}
                            </pre>
                          </div>
                          <div>
                            <span className="font-semibold text-muted-foreground">Validated QueryPlan:</span>
                            <pre className="mt-1 overflow-x-auto rounded bg-card p-2 text-[11px]">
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

      {/* Question Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          handleSubmit();
        }}
        className="flex items-center gap-2 rounded-2xl border border-border bg-card p-2 shadow-sm"
      >
        <input
          type="text"
          aria-label="Ask a question about your data"
          placeholder="Ask about totals, top items, or changes over time..."
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          className="flex-1 bg-transparent px-3 py-2 text-base focus:outline-none"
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
    <div className="h-64 w-full rounded-xl border border-border bg-background p-3">
      <ResponsiveContainer width="100%" height="100%">
        {chartType === "line" ? (
          <LineChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
            <XAxis dataKey="label" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <Tooltip />
            <Line
              type="monotone"
              dataKey="value"
              name={numericKey}
              stroke={DESIGN_TOKENS.chartPalette[0]}
              strokeWidth={2.5}
              dot={{ r: 3 }}
              isAnimationActive={false}
            />
          </LineChart>
        ) : (
          <BarChart data={chartData}>
            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
            <XAxis dataKey="label" tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <YAxis tick={{ fontSize: 11, fill: "hsl(var(--muted-foreground))" }} />
            <Tooltip />
            <Bar
              dataKey="value"
              name={numericKey}
              fill={DESIGN_TOKENS.chartPalette[0]}
              radius={[6, 6, 0, 0]}
              isAnimationActive={false}
            />
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
}

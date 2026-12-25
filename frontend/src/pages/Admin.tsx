import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertCircle, CheckCircle2, Cpu, Filter, Layers, Play, RefreshCw, Send, Sparkles, Users } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { UrgencyBadge } from "@/components/StoryCard";
import { ApiError, apiGet, apiPatch, apiPost } from "@/lib/api";
import { pct, timeAgo, useMe } from "@/lib/hooks";
import type { AdminOverview, Article, Run, UserAdmin } from "@/lib/types";
import { cn } from "@/lib/utils";

const PIPELINE = [
  { key: "ingest", label: "Ingestion", icon: Layers, stage: "ingest", hint: "RSS + seed sources → tag → dedupe → score" },
  { key: "dedupe", label: "Dedupe & merge", icon: Filter, stage: "dedupe", hint: "TF-IDF cosine + AI same-story judge" },
  { key: "score", label: "Score & summarise", icon: Sparkles, stage: "score", hint: "Significance threshold 72 · 3-sentence AI summaries" },
  { key: "briefings", label: "Generate briefings", icon: Cpu, stage: "briefings", hint: "Top 8 per subscriber + why-notes" },
  { key: "send", label: "Dispatch", icon: Send, stage: "send", hint: "HTML email via managed email, A/B subjects" },
] as const;

function Metric({ label, value, testid, sub }: { label: string; value: string | number; testid: string; sub?: string }) {
  return (
    <div className="bg-console p-5" data-testid={testid}>
      <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">{label}</p>
      <p className="mt-2 font-heading text-3xl font-semibold text-[#F1F3F5]">{value}</p>
      {sub && <p className="mt-1 text-xs text-[#8B95A2]">{sub}</p>}
    </div>
  );
}

function RunPanel({ runId }: { runId: string }) {
  const q = useQuery({
    queryKey: ["run", runId],
    queryFn: () => apiGet<Run>(`/admin/runs/${runId}`),
    refetchInterval: (query) => (query.state.data?.status === "running" ? 2000 : false),
  });
  const qc = useQueryClient();
  const run = q.data;
  if (run && run.status !== "running") void qc.invalidateQueries({ queryKey: ["admin-overview"] });
  return (
    <div className="rounded-md border border-[#1E242E] bg-[#0B0D10] p-4 font-mono text-[11px] leading-relaxed text-[#8B95A2]" data-testid="run-log">
      <div className="mb-2 flex items-center gap-2 text-[#F1F3F5]">
        {run?.status === "running" ? (
          <RefreshCw className="size-3.5 animate-spin text-amber-400" />
        ) : run?.status === "failed" ? (
          <AlertCircle className="size-3.5 text-red-400" />
        ) : (
          <CheckCircle2 className="size-3.5 text-green-400" />
        )}
        <span data-testid="run-status">run {run?.stage ?? "…"} · {run?.status ?? "starting"}</span>
      </div>
      <div className="max-h-44 overflow-y-auto">
        {(run?.log ?? []).slice(-14).map((l, i) => (
          <p key={i} className="break-all">{l.replace(/^\S+\s/, "")}</p>
        ))}
      </div>
    </div>
  );
}

function PipelineSection({ data }: { data: AdminOverview }) {
  const [runId, setRunId] = useState<string | null>(null);
  const start = useMutation({
    mutationFn: (stage: string) => apiPost<Run>("/admin/runs", { stage }),
    onSuccess: (r) => {
      setRunId(r.id);
      toast.success(`Pipeline run started: ${r.stage}`);
    },
    onError: () => toast.error("Couldn't start the run"),
  });
  const o = data.overview;
  const counts: Record<string, string> = {
    ingest: `${o.articles_total} articles · ${o.ingested_today} today`,
    dedupe: `${o.duplicates_merged} duplicates merged`,
    score: `${o.passed_threshold} passed threshold`,
    briefings: `${o.subscribers} subscribers`,
    send: `${o.briefings_sent_today} sent today`,
  };
  const lastRun = data.runs[0];
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-heading text-2xl font-semibold text-[#F1F3F5]">Pipeline</h2>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" disabled={start.isPending} onClick={() => start.mutate("all")} className="gap-1.5 border-[#262C36] bg-transparent text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white" data-testid="btn-run-all">
            <Play className="size-3.5" /> Run full pipeline
          </Button>
          <Button size="sm" disabled={start.isPending} onClick={() => start.mutate("send")} className="gap-1.5 bg-terracotta text-white hover:bg-[#B3402A]" data-testid="btn-run-send">
            <Send className="size-3.5" /> Send today's emails
          </Button>
        </div>
      </div>
      <div className="grid gap-px overflow-hidden rounded-md border border-[#1E242E] bg-[#1E242E] md:grid-cols-5" data-testid="pipeline-flow">
        {PIPELINE.map((p, i) => {
          const Icon = p.icon;
          return (
            <div key={p.key} className="group relative bg-console p-4 transition-colors duration-200 hover:bg-[#151920]" data-testid={`pipeline-stage-${p.key}`}>
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">0{i + 1}. {p.label}</span>
                <span className="size-1.5 rounded-full bg-green-500 animate-pulse-glow" />
              </div>
              <Icon className="mt-4 size-5 text-terracotta" />
              <p className="mt-3 text-sm font-semibold text-[#F1F3F5]" data-testid={`pipeline-${p.key}-counter`}>{counts[p.key]}</p>
              <p className="mt-1 text-xs text-[#8B95A2]">{p.hint}</p>
              <button
                type="button"
                onClick={() => start.mutate(p.stage)}
                disabled={start.isPending}
                className="mt-3 font-mono text-[10px] uppercase tracking-[0.1em] text-[#8B95A2] transition-colors hover:text-terracotta"
                data-testid={`btn-run-stage-${p.key}`}
              >
                run stage →
              </button>
            </div>
          );
        })}
      </div>
      {runId ? <RunPanel runId={runId} /> : lastRun && (
        <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="last-run">
          Last run: {lastRun.stage} · {lastRun.status} · {lastRun.trigger} · {timeAgo(lastRun.started_at)}
        </p>
      )}
    </section>
  );
}

const chartTooltip = { contentStyle: { background: "#161A20", border: "1px solid #262C36", borderRadius: 6, color: "#F1F3F5", fontSize: 12 } };

function Analytics({ data }: { data: AdminOverview }) {
  const ab = Object.entries(data.ab_test).sort(([a], [b]) => a.localeCompare(b)).map(([v, s]) => ({
    variant: v === "a" ? "A · lead headline" : "B · count + role", open: +(s.open_rate * 100).toFixed(1), ctr: +(s.ctr * 100).toFixed(1), sends: s.sends,
  }));
  const topics = data.ctr_by_topic.map((t) => ({ topic: t.topic_label, ctr: +(t.ctr * 100).toFixed(1) }));
  const groups = [...data.groups].sort((a, b) => a.group.localeCompare(b.group));
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="rounded-md border border-[#1E242E] bg-console p-5" data-testid="chart-ab-test">
        <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">Subject line A/B test</p>
        <p className="mt-1 text-sm text-[#F1F3F5]">Open rate vs CTR by variant (%)</p>
        <div className="mt-4 h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={ab}>
              <CartesianGrid stroke="#1E242E" vertical={false} />
              <XAxis dataKey="variant" tick={{ fill: "#8B95A2", fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: "#8B95A2", fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip {...chartTooltip} cursor={{ fill: "#1E242E" }} />
              <Bar dataKey="open" name="Open rate" fill="#E2735A" radius={[3, 3, 0, 0]} />
              <Bar dataKey="ctr" name="CTR" fill="#4FA383" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="rounded-md border border-[#1E242E] bg-console p-5" data-testid="chart-topic-ctr">
        <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">CTR by story category</p>
        <p className="mt-1 text-sm text-[#F1F3F5]">Clicks per story slot (%) · top categories by volume</p>
        <div className="mt-4 h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={topics} layout="vertical" margin={{ left: 20 }}>
              <CartesianGrid stroke="#1E242E" horizontal={false} />
              <XAxis type="number" tick={{ fill: "#8B95A2", fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="topic" width={120} tick={{ fill: "#8B95A2", fontSize: 10 }} axisLine={false} tickLine={false} />
              <Tooltip {...chartTooltip} cursor={{ fill: "#1E242E" }} />
              <Bar dataKey="ctr" name="CTR" fill="#C84B31" radius={[0, 3, 3, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="grid gap-px overflow-hidden rounded-md border border-[#1E242E] bg-[#1E242E] sm:grid-cols-2 lg:col-span-2" data-testid="personalisation-lift">
        <div className="bg-console p-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">Personalised vs control</p>
          <div className="mt-3 space-y-2">
            {groups.map((g) => (
              <div key={g.group} className="flex items-center gap-3" data-testid={`group-${g.group}`}>
                <span className="w-28 text-sm capitalize text-[#F1F3F5]">{g.group}</span>
                <div className="h-2 flex-1 rounded-full bg-[#1E242E]">
                  <div className={cn("h-2 rounded-full", g.group === "control" ? "bg-[#8B95A2]" : "bg-terracotta")} style={{ width: `${Math.min(g.ctr * 250, 100)}%` }} />
                </div>
                <span className="w-14 text-right font-mono text-xs text-[#F1F3F5]">{pct(g.ctr)}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="bg-console p-5">
          <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">CTR by reader tenure</p>
          <div className="mt-3 space-y-2">
            {data.tenure.map((t) => (
              <div key={t.bucket} className="flex items-center justify-between text-sm" data-testid={`tenure-${t.bucket.split(" ")[0]}`}>
                <span className="text-[#F1F3F5]">{t.bucket}</span>
                <span className="font-mono text-xs text-[#8B95A2]">{t.sends} sends · <span className="text-[#F1F3F5]">{pct(t.ctr)}</span></span>
              </div>
            ))}
          </div>
        </div>
      </div>
      <p className="text-xs text-[#8B95A2] lg:col-span-2" data-testid="demo-cohort-note">
        Engagement figures include a SIMULATED demo cohort of {data.overview.demo_cohort} synthetic readers (modelled opens/clicks, never emailed) until real subscriber history accumulates.
      </p>
    </div>
  );
}

function ArticlesTable() {
  const [filter, setFilter] = useState("all");
  const q = useQuery({ queryKey: ["admin-articles", filter], queryFn: () => apiGet<Article[]>(`/admin/articles?filter=${filter}&limit=60`) });
  const LABELS: Record<string, string> = { all: "All ingested", passed: "Passed threshold", rejected: "Below threshold", duplicates: "Merged duplicates" };
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-[#8B95A2]">Latest ingested articles with AI tags, urgency and significance.</p>
        <Select value={filter} onValueChange={(v: string) => setFilter(v)}>
          <SelectTrigger className="w-48 border-[#262C36] bg-console text-[#F1F3F5]" data-testid="select-article-filter">
            <SelectValue>{(v) => LABELS[v as string]}</SelectValue>
          </SelectTrigger>
          <SelectContent>
            {Object.entries(LABELS).map(([k, l]) => <SelectItem key={k} value={k} data-testid={`article-filter-${k}`}>{l}</SelectItem>)}
          </SelectContent>
        </Select>
      </div>
      <div className="overflow-hidden rounded-md border border-[#1E242E] bg-console">
        <Table data-testid="articles-table">
          <TableHeader>
            <TableRow className="border-[#1E242E] hover:bg-transparent">
              {["Article", "Topic", "Urgency", "Sig.", "Status"].map((h) => <TableHead key={h} className="text-[#8B95A2]">{h}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {q.data?.map((a) => (
              <TableRow key={a.id} className="border-[#1E242E] hover:bg-[#151920]" data-testid="article-row">
                <TableCell className="max-w-md whitespace-normal">
                  <a href={a.url} target="_blank" rel="noopener noreferrer" className="text-sm text-[#F1F3F5] hover:text-terracotta">{a.title}</a>
                  <p className="mt-0.5 text-xs text-[#8B95A2]">{a.source}{a.paywalled ? " · paywalled" : ""}{a.kind === "opinion" ? " · opinion" : ""} · {timeAgo(a.published_at)}</p>
                </TableCell>
                <TableCell className="font-mono text-[11px] text-[#8B95A2]">{a.topic ?? "pending"}</TableCell>
                <TableCell>{a.urgency ? <UrgencyBadge urgency={a.urgency} /> : <span className="text-xs text-[#8B95A2]">—</span>}</TableCell>
                <TableCell className="font-mono text-xs text-[#F1F3F5]">{a.significance_score ?? "—"}</TableCell>
                <TableCell className="text-xs">
                  {!a.is_canonical ? <span className="text-amber-400">duplicate</span> : a.passed ? <span className="text-green-400">passed</span> : a.passed === false ? <span className="text-[#8B95A2]">below</span> : <span className="text-[#8B95A2]">queued</span>}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {q.isPending && <p className="p-4 text-sm text-[#8B95A2]">Loading…</p>}
        {q.data?.length === 0 && <p className="p-4 text-sm text-[#8B95A2]" data-testid="articles-empty">Nothing here yet.</p>}
      </div>
    </div>
  );
}

function UsersTable() {
  const qc = useQueryClient();
  const { data: me } = useMe();
  const q = useQuery({ queryKey: ["admin-users"], queryFn: () => apiGet<UserAdmin[]>("/users") });
  const setRole = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) => apiPatch<UserAdmin>(`/users/${id}/role`, { role }),
    onSuccess: () => {
      toast.success("Role updated");
      void qc.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (e) => toast.error(e instanceof ApiError && e.status === 409 ? "Keep at least one admin." : "Couldn't change role"),
  });
  const real = (q.data ?? []).filter((u) => !u.synthetic);
  return (
    <div className="overflow-hidden rounded-md border border-[#1E242E] bg-console">
      <Table data-testid="users-table">
        <TableHeader>
          <TableRow className="border-[#1E242E] hover:bg-transparent">
            {["Subscriber", "Role / industry", "Seniority", "Onboarded", "Access"].map((h) => <TableHead key={h} className="text-[#8B95A2]">{h}</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {real.map((u) => (
            <TableRow key={u.user_id} className="border-[#1E242E] hover:bg-[#151920]" data-testid="user-row">
              <TableCell>
                <p className="text-sm text-[#F1F3F5]">{u.name ?? "—"}</p>
                <p className="text-xs text-[#8B95A2]">{u.email}</p>
              </TableCell>
              <TableCell className="text-xs text-[#8B95A2]">{(u.job_role ?? "—").replace(/-/g, " ")} · {(u.industry ?? "—").replace(/-/g, " ")}</TableCell>
              <TableCell className="text-xs text-[#8B95A2]">{u.seniority ?? "—"}</TableCell>
              <TableCell className="text-xs">{u.onboarding_complete ? <span className="text-green-400">yes</span> : <span className="text-[#8B95A2]">no</span>}</TableCell>
              <TableCell>
                <Select value={u.role} onValueChange={(v: string) => setRole.mutate({ id: u.user_id, role: v })}>
                  <SelectTrigger size="sm" className="w-28 border-[#262C36] bg-transparent text-[#F1F3F5]" disabled={u.user_id === me?.user_id} data-testid={`select-role-${u.user_id}`}>
                    <SelectValue>{(v) => String(v)}</SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="admin">admin</SelectItem>
                    <SelectItem value="member">member</SelectItem>
                  </SelectContent>
                </Select>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {q.isPending && <p className="p-4 text-sm text-[#8B95A2]">Loading…</p>}
    </div>
  );
}

export default function Admin() {
  const q = useQuery({ queryKey: ["admin-overview"], queryFn: () => apiGet<AdminOverview>("/admin/overview"), refetchInterval: 30000 });
  const d = q.data;
  return (
    <div className="dark min-h-[calc(100svh-3.5rem)] bg-[#090B0E] text-[#F1F3F5]">
      <div className="mx-auto max-w-7xl space-y-8 px-4 py-8 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <p className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.12em] text-[#8B95A2]">
              <span className="size-1.5 rounded-full bg-green-500 animate-pulse-glow" /> Operational · ingest every 2h · generate 05:00 · deliver 06:30 UTC
            </p>
            <h1 className="mt-2 font-heading text-3xl font-semibold sm:text-4xl">Operations console</h1>
          </div>
          {d?.runs[0] && <p className="font-mono text-xs text-[#8B95A2]" data-testid="last-ingest">Last run {timeAgo(d.runs[0].started_at)}</p>}
        </div>

        {q.isError && <p className="text-sm text-red-400" data-testid="admin-error">Couldn't load the console. Refresh to retry.</p>}

        <div className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-[#1E242E] bg-[#1E242E] lg:grid-cols-4" data-testid="telemetry">
          <Metric testid="metric-ingested" label="Articles ingested" value={d?.overview.articles_total ?? "—"} sub={`${d?.overview.ingested_today ?? 0} today`} />
          <Metric testid="metric-duplicates" label="Duplicates merged" value={d?.overview.duplicates_merged ?? "—"} />
          <Metric testid="metric-passed" label="Passed threshold" value={d?.overview.passed_threshold ?? "—"} />
          <Metric testid="metric-sent" label="Briefings sent" value={d?.overview.briefings_sent_total ?? "—"} sub={`${d?.overview.subscribers ?? 0} real subscribers`} />
        </div>

        {d && <PipelineSection data={d} />}

        <div className="grid gap-6 lg:grid-cols-2">
          <section className="rounded-md border border-[#1E242E] bg-console p-6" data-testid="audit-panel">
            <p className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta"><Sparkles className="size-3.5" /> AI daily audit {d?.audit ? `· ${d.audit.date}` : ""}</p>
            <p className="mt-3 font-heading text-lg leading-relaxed text-[#F1F3F5]" data-testid="audit-narrative">
              {d?.audit?.narrative ?? "The first audit is written after today's scoring stage completes."}
            </p>
          </section>
          <section className="rounded-md border border-[#1E242E] bg-console p-6" data-testid="insight-panel">
            <p className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta"><Users className="size-3.5" /> Weekly personalisation review {d?.insight ? `· week of ${d.insight.week_of}` : ""}</p>
            <p className="mt-3 font-heading text-lg leading-relaxed text-[#F1F3F5]" data-testid="insight-narrative">
              {d?.insight?.narrative ?? "The weekly review runs every Monday at 07:00 UTC."}
            </p>
          </section>
        </div>

        <Tabs defaultValue="analytics">
          <TabsList className="bg-[#161A20]" data-testid="admin-tabs">
            <TabsTrigger value="analytics" data-testid="tab-analytics">Engagement</TabsTrigger>
            <TabsTrigger value="articles" data-testid="tab-articles">Article feed</TabsTrigger>
            <TabsTrigger value="users" data-testid="tab-users">Subscribers</TabsTrigger>
          </TabsList>
          <TabsContent value="analytics" className="mt-5">{d && <Analytics data={d} />}</TabsContent>
          <TabsContent value="articles" className="mt-5"><ArticlesTable /></TabsContent>
          <TabsContent value="users" className="mt-5"><UsersTable /></TabsContent>
        </Tabs>
      </div>
    </div>
  );
}

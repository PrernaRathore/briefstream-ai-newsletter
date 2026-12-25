import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ArrowUpRight, Hash, Send, Sheet, Star, Users, X } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ApiError, apiGet, apiPost, apiPut } from "@/lib/api";
import { parseUtc, timeAgo } from "@/lib/hooks";
import type { TaskOutcomesOut, CompaniesOut, DigestPreview, SourceTrial, SourceSuggestion, CompanyNewsItem, HubSpotStatus, LeaderRow, PicksOut, SourceQuality, SheetsStatus, SlackChannel, SlackStatus, SpotlightOut, WeightHistory } from "@/lib/types";

const GROUP_COLORS = ["#E2735A", "#4FA383", "#F59E0B", "#7FA7E0", "#C08BD9", "#F1F3F5"];
const tip = { contentStyle: { background: "#161A20", border: "1px solid #262C36", borderRadius: 6, color: "#F1F3F5", fontSize: 12 } };
const shortDate = (iso: string) => (parseUtc(iso) ?? new Date()).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
const errText = (e: unknown) => {
  if (!(e instanceof ApiError)) return "Something went wrong";
  const d = (e.body as { detail?: unknown } | null)?.detail;
  return typeof d === "string" ? d : e.message;
};

// ------------------------------------------------------------------ tuning history

export function HistoryDialog({ segment, onClose }: { segment: string | null; onClose: () => void }) {
  const q = useQuery({
    queryKey: ["weight-history", segment],
    queryFn: () => apiGet<WeightHistory>(`/admin/weights/${encodeURIComponent(segment ?? "")}/history`),
    enabled: segment !== null,
  });
  const d = q.data;
  const groups = [...new Set((d?.points ?? []).flatMap((p) => Object.keys(p.weights)))].sort();
  // x is the run number (unique even when two manual runs share a minute); ticks show the run time.
  const rows = (d?.points ?? []).map((p, i) => ({ x: i, ctr: +(p.ctr * 100).toFixed(2), ...p.weights }));
  const label = (i: number) => (d?.points[i] ? shortDate(d.points[i].at) : "");
  // Each lock/unlock/reset sits on the first run at or after it (or the latest run if none since).
  const marks = (d?.events ?? []).map((e) => {
    const t = parseUtc(e.at)?.getTime() ?? 0;
    const idx = (d?.points ?? []).findIndex((p) => (parseUtc(p.at)?.getTime() ?? 0) >= t);
    return { ...e, x: idx >= 0 ? idx : rows.length - 1 };
  });
  const markColor = { lock: "#F59E0B", unlock: "#8B95A2", reset: "#E2735A" } as const;
  return (
    <Dialog open={segment !== null} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="dark max-h-[88svh] overflow-y-auto border border-[#262C36] bg-[#161A20] text-[#F1F3F5] sm:max-w-3xl" data-testid="history-dialog">
        <DialogHeader>
          <DialogTitle className="pr-8" data-testid="history-title">{d?.label ?? "Loading…"} · tuning history</DialogTitle>
          <DialogDescription>Weight per topic group after each tuning run (left axis), click rate per story (dashed, right axis). Markers show locks, unlocks and resets.</DialogDescription>
        </DialogHeader>
        {d && rows.length < 2 && (
          <p className="rounded border border-dashed border-[#262C36] p-4 text-sm text-[#8B95A2]" data-testid="history-sparse">
            {rows.length === 0 ? "No tuning runs recorded for this segment yet." : "One run recorded so far. The trend line appears after the next weekly tuning."}
          </p>
        )}
        {rows.length > 0 && (
          <div className="h-72" data-testid="history-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rows} margin={{ left: -10, right: 4, top: 10 }}>
                <CartesianGrid stroke="#1E242E" />
                <XAxis dataKey="x" type="number" domain={[0, Math.max(rows.length - 1, 1)]} ticks={rows.map((r) => r.x)} tickFormatter={label} tick={{ fill: "#8B95A2", fontSize: 10 }} axisLine={false} tickLine={false} />
                <YAxis yAxisId="w" domain={[0.5, 2]} ticks={[0.5, 1, 1.5, 2]} tick={{ fill: "#8B95A2", fontSize: 10 }} tickFormatter={(v: number) => `${v}×`} axisLine={false} tickLine={false} />
                <YAxis yAxisId="c" orientation="right" tick={{ fill: "#8B95A2", fontSize: 10 }} tickFormatter={(v: number) => `${v}%`} axisLine={false} tickLine={false} />
                <ReferenceLine yAxisId="w" y={1} stroke="#4A525E" strokeDasharray="2 4" />
                {marks.map((m, i) => (
                  <ReferenceLine key={i} yAxisId="w" x={m.x} stroke={markColor[m.action]} strokeDasharray="4 3"
                    label={{ value: m.action, fill: markColor[m.action], fontSize: 10, position: i % 2 ? "insideBottomRight" : "insideTopRight" }} />
                ))}
                <Tooltip {...tip} labelFormatter={(v) => `Run ${Number(v) + 1} · ${label(Number(v))}`} />
                <Legend wrapperStyle={{ fontSize: 11, color: "#8B95A2" }} />
                {groups.map((g, i) => (
                  <Line key={g} yAxisId="w" type="monotone" dataKey={g} stroke={GROUP_COLORS[i % GROUP_COLORS.length]} strokeWidth={2} dot={{ r: 3 }} isAnimationActive={false} />
                ))}
                <Line yAxisId="c" type="monotone" dataKey="ctr" name="click rate %" stroke="#8B95A2" strokeDasharray="5 4" dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
        {d && d.events.length > 0 && (
          <ul className="space-y-1 font-mono text-[11px] text-[#8B95A2]" data-testid="history-events">
            {d.events.map((e, i) => (
              <li key={i}><span style={{ color: markColor[e.action] }}>{e.action}</span> · {e.by ?? "—"} · {shortDate(e.at)}</li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ------------------------------------------------------------------ spotlight

export function SpotlightPanel() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-spotlight"], queryFn: () => apiGet<SpotlightOut>("/admin/spotlight") });
  const refresh = () => void qc.invalidateQueries({ queryKey: ["admin-spotlight"] });
  const feature = useMutation({
    mutationFn: (article_id: string) => apiPost("/admin/spotlight", { article_id }),
    onSuccess: () => { toast.success("Featured as Readers' pick for the next 7 days of emails"); refresh(); },
    onError: (e) => toast.error(errText(e)),
  });
  const clear = useMutation({
    mutationFn: () => apiPost("/admin/spotlight/clear", {}),
    onSuccess: () => { toast.success("Spotlight removed from upcoming emails"); refresh(); },
    onError: (e) => toast.error(errText(e)),
  });
  const d = q.data;
  const top = d?.candidates[0];
  const isFeatured = (id: string) => d?.featured?.article.article_id === id;
  return (
    <section className="rounded-md border border-[#1E242E] bg-console p-6" data-testid="spotlight-panel">
      <p className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta"><Star className="size-3.5" /> Story spotlight · most loved this week</p>
      {q.isPending && <p className="mt-3 text-sm text-[#8B95A2]">Loading…</p>}
      {d && !top && !d.featured && <p className="mt-3 text-sm text-[#8B95A2]" data-testid="spotlight-empty">No story has enough clicks or votes this week yet.</p>}
      {top && (
        <div className="mt-3" data-testid="spotlight-top">
          <a href={top.url} target="_blank" rel="noopener noreferrer" className="group inline-flex items-start gap-1 font-heading text-lg leading-snug text-[#F1F3F5] hover:text-terracotta">
            {top.title}<ArrowUpRight className="mt-1 size-4 shrink-0 opacity-50 group-hover:opacity-100" />
          </a>
          <p className="mt-1 text-xs text-[#8B95A2]">{top.source} · {top.topic_label}</p>
          <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-[#C9CED4]">{top.summary}</p>
          <p className="mt-2 font-mono text-[11px] text-[#8B95A2]" data-testid="spotlight-stats">
            {top.clicks} {top.clicks === 1 ? "click" : "clicks"} ({top.real_clicks} real) · <span className="text-green-400">▲{top.more}</span> <span className="text-red-400">▼{top.less}</span> · love score {top.love}
          </p>
          <div className="mt-3">
            {isFeatured(top.article_id) ? (
              <span className="inline-flex items-center gap-1.5 rounded-sm bg-amber-500/15 px-2 py-1 text-xs text-amber-400" data-testid="spotlight-featured-badge">
                <Star className="size-3" /> In emails until {shortDate(d!.featured!.until)}
              </span>
            ) : (
              <Button size="sm" disabled={feature.isPending} onClick={() => feature.mutate(top.article_id)} className="gap-1.5 bg-terracotta text-white hover:bg-[#B3402A]" data-testid="btn-feature-top">
                <Star className="size-3.5" /> Feature in next week's emails
              </Button>
            )}
          </div>
        </div>
      )}
      {d && d.candidates.length > 1 && (
        <div className="mt-4 border-t border-[#1E242E] pt-3">
          <p className="mb-1.5 text-xs text-[#8B95A2]">Runners-up</p>
          {d.candidates.slice(1).map((c) => (
            <div key={c.article_id} className="flex items-center justify-between gap-3 py-1 text-sm" data-testid="spotlight-runner-up">
              <span className="line-clamp-1 text-[#F1F3F5]">{c.title}</span>
              {isFeatured(c.article_id) ? <span className="shrink-0 text-xs text-amber-400">featured</span> : (
                <button type="button" onClick={() => feature.mutate(c.article_id)} className="shrink-0 text-xs text-[#8B95A2] hover:text-terracotta" data-testid="btn-feature-runner-up">feature</button>
              )}
            </div>
          ))}
        </div>
      )}
      {d?.featured && (
        <div className="mt-4 flex items-center justify-between gap-3 border-t border-[#1E242E] pt-3 text-xs text-[#8B95A2]" data-testid="spotlight-current">
          <span>Featured now: <span className="text-[#F1F3F5]">{d.featured.article.title}</span> · by {d.featured.featured_by} · {timeAgo(d.featured.featured_at)}</span>
          <button type="button" disabled={clear.isPending} onClick={() => clear.mutate()} className="inline-flex shrink-0 items-center gap-1 hover:text-red-400" data-testid="btn-clear-spotlight">
            <X className="size-3.5" /> Remove
          </button>
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ slack

export function SlackPanel() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-slack"], queryFn: () => apiGet<SlackStatus>("/admin/slack") });
  const connected = q.data?.connected ?? false;
  const ch = useQuery({ queryKey: ["admin-slack-channels"], queryFn: () => apiGet<SlackChannel[]>("/admin/slack/channels"), enabled: connected });
  const [picked, setPicked] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (c: SlackChannel) => apiPut<SlackStatus>("/admin/slack", { channel_id: c.id, channel_name: c.name }),
    onSuccess: (s) => { qc.setQueryData(["admin-slack"], s); toast.success(`Weekly digest will post to #${s.channel_name}`); },
    onError: (e) => toast.error(errText(e)),
  });
  const test = useMutation({
    mutationFn: () => apiPost<{ channel: string }>("/admin/slack/test", {}),
    onSuccess: (r) => { toast.success(`Posted the latest review to #${r.channel}`); void qc.invalidateQueries({ queryKey: ["admin-slack"] }); },
    onError: (e) => { toast.error(errText(e)); void qc.invalidateQueries({ queryKey: ["admin-slack"] }); },
  });
  const alerts = useMutation({
    mutationFn: (enabled: boolean) => apiPut<SlackStatus>("/admin/slack/alerts", { enabled }),
    onSuccess: (st) => { qc.setQueryData(["admin-slack"], st); toast.success(st.alerts_enabled ? "Pipeline alerts are on" : "Pipeline alerts are off"); },
    onError: (e) => toast.error(errText(e)),
  });
  const testAlert = useMutation({
    mutationFn: () => apiPost<{ channel: string }>("/admin/slack/alert-test", {}),
    onSuccess: (r) => { toast.success(`Test alert posted to #${r.channel}`); void qc.invalidateQueries({ queryKey: ["admin-slack"] }); },
    onError: (e) => { toast.error(errText(e)); void qc.invalidateQueries({ queryKey: ["admin-slack"] }); },
  });
  const s = q.data;
  const value = picked ?? s?.channel_id ?? "";
  const names = Object.fromEntries((ch.data ?? []).map((c) => [c.id, c.name]));
  return (
    <section className="rounded-md border border-[#1E242E] bg-console p-6" data-testid="slack-panel">
      <p className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta"><Hash className="size-3.5" /> Slack weekly digest · Mondays 07:00 UTC</p>
      {q.isPending && <p className="mt-3 text-sm text-[#8B95A2]">Checking Slack…</p>}
      {s && !connected && (
        <p className="mt-3 text-sm text-[#8B95A2]" data-testid="slack-not-connected">
          Slack isn't connected yet. Once it is, pick a channel here and every weekly review, with its top weight changes, is posted there automatically.
        </p>
      )}
      {s && connected && (
        <div className="mt-3 space-y-3">
          <p className="text-sm text-[#F1F3F5]" data-testid="slack-status">
            Connected to <span className="font-semibold">{s.team}</span>
            {s.channel_name ? <> · posting to <span className="font-semibold">#{s.channel_name}</span></> : " · choose a channel"}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Select value={value} onValueChange={(v: string) => setPicked(v)}>
              <SelectTrigger className="w-56 border-[#262C36] bg-transparent text-[#F1F3F5]" data-testid="select-slack-channel">
                <SelectValue placeholder={ch.isPending ? "Loading channels…" : "Pick a channel"}>{(v) => (v ? `#${names[v as string] ?? s.channel_name ?? ""}` : "Pick a channel")}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {(ch.data ?? []).map((c) => <SelectItem key={c.id} value={c.id} data-testid={`slack-channel-${c.name}`}>#{c.name}{c.private ? " (private)" : ""}</SelectItem>)}
              </SelectContent>
            </Select>
            <Button size="sm" variant="outline" disabled={!picked || picked === s.channel_id || save.isPending}
              onClick={() => { const c = ch.data?.find((x) => x.id === picked); if (c) save.mutate(c); }}
              className="border-[#262C36] bg-transparent text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white" data-testid="btn-save-slack-channel">Save channel</Button>
            <Button size="sm" disabled={!s.channel_id || test.isPending} onClick={() => test.mutate()} className="gap-1.5 bg-terracotta text-white hover:bg-[#B3402A]" data-testid="btn-slack-post-now">
              <Send className="size-3.5" /> {test.isPending ? "Posting…" : "Post latest review now"}
            </Button>
          </div>
          {ch.isError && <p className="text-xs text-red-400">Couldn't list channels: {errText(ch.error)}</p>}
          <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="slack-last">
            {s.last_post_at ? `Last posted ${timeAgo(s.last_post_at)}` : "Nothing posted yet"}
            {s.last_error && <span className="text-red-400"> · last error: {s.last_error}</span>}
          </p>
          <div className="mt-4 space-y-2 border-t border-[#1E242E] pt-4" data-testid="slack-alerts">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-[#F1F3F5]">
                <span className="font-semibold">Pipeline alerts</span>{" "}
                <span className={s.alerts_enabled ? "text-emerald-400" : "text-[#8B95A2]"} data-testid="slack-alerts-state">{s.alerts_enabled ? "on" : "off"}</span>
              </p>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" disabled={alerts.isPending} onClick={() => alerts.mutate(!s.alerts_enabled)}
                  className="border-[#262C36] bg-transparent text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white" data-testid="btn-toggle-slack-alerts">
                  {s.alerts_enabled ? "Turn off" : "Turn on"}
                </Button>
                <Button size="sm" variant="outline" disabled={!s.channel_id || !s.alerts_enabled || testAlert.isPending} onClick={() => testAlert.mutate()}
                  className="border-[#262C36] bg-transparent text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white" data-testid="btn-slack-test-alert">
                  {testAlert.isPending ? "Posting…" : "Send test alert"}
                </Button>
              </div>
            </div>
            <p className="text-[11px] text-[#8B95A2]">Posts to the same channel when a pipeline run fails, briefings fail to send, or the daily AI audit flags issues.</p>
            <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="slack-last-alert">
              {s.last_alert_at ? `Last alert ${timeAgo(s.last_alert_at)} · ${s.last_alert}` : "No alerts yet"} · {s.slack_readers} reader{s.slack_readers === 1 ? "" : "s"} get briefings by Slack DM
            </p>
          </div>
          <PicksSection hasChannel={!!s.channel_id} />
        </div>
      )}
      <p className="mt-3 text-[11px] text-[#8B95A2]">Each post carries the AI review, overall CTR, segments tuned and locked, and the top 5 weight changes with their votes.</p>
    </section>
  );
}

// ------------------------------------------------------------------ Google Sheets analytics export

export function SheetsPanel() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-sheets"], queryFn: () => apiGet<SheetsStatus>("/admin/sheets") });
  const done = (msg: string) => (st: SheetsStatus) => { qc.setQueryData(["admin-sheets"], st); toast.success(msg); };
  const fail = (e: unknown) => { toast.error(errText(e)); void qc.invalidateQueries({ queryKey: ["admin-sheets"] }); };
  const create = useMutation({ mutationFn: () => apiPost<SheetsStatus>("/admin/sheets/create", {}), onSuccess: done("Analytics sheet created and filled with past reviews"), onError: fail });
  const sync = useMutation({
    mutationFn: () => apiPost<{ exported: number }>("/admin/sheets/sync", {}),
    onSuccess: (r) => { toast.success(r.exported ? `Added ${r.exported} review${r.exported === 1 ? "" : "s"} to the sheet` : "The sheet is already up to date"); void qc.invalidateQueries({ queryKey: ["admin-sheets"] }); },
    onError: fail,
  });
  const monthly = useMutation({
    mutationFn: () => apiPost<{ month: string }>("/admin/sheets/monthly", {}),
    onSuccess: (r) => { toast.success(`Monthly summary for ${r.month} added to the sheet`); void qc.invalidateQueries({ queryKey: ["admin-sheets"] }); },
    onError: fail,
  });
  const sources = useMutation({ mutationFn: () => apiPost<SheetsStatus>("/admin/sheets/sources", {}), onSuccess: (st) => done(`${st.team_sources.length} team source${st.team_sources.length === 1 ? "" : "s"} active`)(st), onError: fail });
  const auto = useMutation({ mutationFn: (v: boolean) => apiPut<SheetsStatus>("/admin/sheets", { auto_export: v }), onSuccess: (st) => done(st.auto_export ? "Each Monday review will be added automatically" : "Automatic export is off")(st), onError: fail });
  const s = q.data;
  const btn = "border-[#262C36] bg-transparent text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white";
  return (
    <section className="rounded-md border border-[#1E242E] bg-console p-6" data-testid="sheets-panel">
      <p className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta"><Sheet className="size-3.5" /> Analytics sheet · Google Sheets</p>
      {q.isPending && <p className="mt-3 text-sm text-[#8B95A2]">Checking Google Sheets…</p>}
      {s && !s.connected && <p className="mt-3 text-sm text-[#8B95A2]" data-testid="sheets-not-connected">Google Sheets isn't reachable right now. Reconnect it in the chat to export weekly analytics.</p>}
      {s?.connected && !s.spreadsheet_id && (
        <div className="mt-3 space-y-3">
          <p className="text-sm text-[#F1F3F5]" data-testid="sheets-status">
            Create a sheet in your Google account with tabs for weekly CTR (with a chart), top weight changes, CTR by seniority, a monthly AI summary and team source ideas. Every Monday review is then added automatically.
          </p>
          <Button size="sm" disabled={create.isPending} onClick={() => create.mutate()} className="gap-1.5 bg-terracotta text-white hover:bg-[#B3402A]" data-testid="btn-create-sheet">
            <Sheet className="size-3.5" /> {create.isPending ? "Creating…" : `Create analytics sheet${s.pending_count ? ` with ${s.pending_count} past reviews` : ""}`}
          </Button>
        </div>
      )}
      {s?.connected && s.spreadsheet_id && (
        <div className="mt-3 space-y-3">
          <p className="text-sm text-[#F1F3F5]" data-testid="sheets-status">
            {s.exported_count} review{s.exported_count === 1 ? "" : "s"} exported{s.last_week ? `, latest week of ${s.last_week}` : ""}
            {s.pending_count > 0 && <span className="text-amber-400"> · {s.pending_count} waiting</span>}
          </p>
          <div className="flex flex-wrap items-center gap-2">
            {s.url && (
              <a href={s.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 rounded-md bg-terracotta px-3 py-1.5 text-sm text-white transition-colors hover:bg-[#B3402A]" data-testid="link-open-sheet">
                Open sheet <ArrowUpRight className="size-3.5" />
              </a>
            )}
            <Button size="sm" variant="outline" disabled={sync.isPending} onClick={() => sync.mutate()} className={btn} data-testid="btn-sync-sheet">{sync.isPending ? "Syncing…" : "Sync now"}</Button>
            <Button size="sm" variant="outline" disabled={auto.isPending} onClick={() => auto.mutate(!s.auto_export)} className={btn} data-testid="btn-toggle-sheet-auto">
              {s.auto_export ? "Turn off Monday export" : "Turn on Monday export"}
            </Button>
          </div>
          <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="sheets-monthly">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Monthly summary</span> <span className="text-[#8B95A2]">· first Monday of each month</span></p>
              <Button size="sm" variant="outline" disabled={monthly.isPending} onClick={() => monthly.mutate()} className={btn} data-testid="btn-sheet-monthly">{monthly.isPending ? "Writing…" : "Write it now"}</Button>
            </div>
            <p className="text-[11px] text-[#8B95A2]" data-testid="sheets-monthly-last">AI compares each seniority segment across the last four weeks{s.last_monthly_at ? ` · last written ${timeAgo(s.last_monthly_at)}` : ""}.</p>
          </div>
          <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="sheets-sources">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Source ideas</span> <span className="text-[#8B95A2]">· {s.team_sources.length} added by the team</span></p>
              <Button size="sm" variant="outline" disabled={sources.isPending} onClick={() => sources.mutate()} className={btn} data-testid="btn-sheet-sources">{sources.isPending ? "Checking…" : "Check now"}</Button>
            </div>
            <p className="text-[11px] text-[#8B95A2]">Share the sheet with your team. Anyone can add a name and an RSS feed URL on the "Source ideas" tab; every ingest (every 2 hours) checks new rows, writes a status beside them and starts pulling stories from valid feeds.</p>
            {s.team_sources.length > 0 && <SourceQualityList />}
            <TrialsList />
            <SuggestionsList />
            {s.paused_sources.length > 0 && (
              <ul className="space-y-1" data-testid="sheets-paused-sources">
                {s.paused_sources.map((t) => (
                  <li key={t.url} className="text-[11px] text-red-300" data-testid={`paused-source-${t.name}`}>
                    Paused · {t.name} (score {t.pause_score ?? "?"}{t.paused_at ? `, ${timeAgo(t.paused_at)}` : ""}). Clear its Status cell in the sheet to retry.
                  </li>
                ))}
              </ul>
            )}
          </div>
          <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="sheets-last">
            Monday export {s.auto_export ? "on" : "off"} · {s.last_export_at ? `last synced ${timeAgo(s.last_export_at)}` : "not synced yet"}
            {s.last_error && <span className="text-red-400"> · last error: {s.last_error}</span>}
          </p>
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ Slack story picks

function PicksSection({ hasChannel }: { hasChannel: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-picks"], queryFn: () => apiGet<PicksOut>("/admin/slack/picks") });
  const set = (p: PicksOut) => qc.setQueryData(["admin-picks"], p);
  const toggle = useMutation({ mutationFn: (v: boolean) => apiPut<PicksOut>("/admin/slack/picks", { enabled: v }), onSuccess: (p) => { set(p); toast.success(p.enabled ? "Daily story picks are on" : "Daily story picks are off"); }, onError: (e) => toast.error(errText(e)) });
  const post = useMutation({ mutationFn: () => apiPost<PicksOut>("/admin/slack/picks", {}), onSuccess: (p) => { set(p); toast.success(`Posted ${p.items.length} story picks to #${p.channel_name}`); }, onError: (e) => toast.error(errText(e)) });
  const shout = useMutation({ mutationFn: () => apiPost<PicksOut>("/admin/slack/shoutout", {}), onSuccess: (p) => { set(p); toast.success(`Shout-out posted for ${p.last_shoutout_name}`); }, onError: (e) => toast.error(errText(e)) });
  const collect = useMutation({ mutationFn: () => apiPost<PicksOut>("/admin/slack/picks/collect", {}), onSuccess: (p) => { set(p); toast.success("Reactions refreshed"); }, onError: (e) => toast.error(errText(e)) });
  const p = q.data;
  const btn = "border-[#262C36] bg-transparent text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white";
  return (
    <div className="mt-4 space-y-2 border-t border-[#1E242E] pt-4" data-testid="slack-picks">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Team story picks</span>{" "}
          <span className={p?.enabled ? "text-emerald-400" : "text-[#8B95A2]"} data-testid="slack-picks-state">{p?.enabled ? "on · daily 16:00 UTC" : "off"}</span></p>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" disabled={!p || toggle.isPending} onClick={() => p && toggle.mutate(!p.enabled)} className={btn} data-testid="btn-toggle-slack-picks">{p?.enabled ? "Turn off" : "Turn on"}</Button>
          <Button size="sm" variant="outline" disabled={!hasChannel || post.isPending} onClick={() => post.mutate()} className={btn} data-testid="btn-slack-post-picks">{post.isPending ? "Posting…" : "Post picks now"}</Button>
          {p?.posted_at && <Button size="sm" variant="outline" disabled={collect.isPending} onClick={() => collect.mutate()} className={btn} data-testid="btn-slack-collect-picks">{collect.isPending ? "Reading…" : "Refresh reactions"}</Button>}
        </div>
      </div>
      <p className="text-[11px] text-[#8B95A2]">Posts the day's top stories, numbered. Each teammate who reacts with a story's number gives it a boost in every reader's next briefing (for 36 hours).</p>
      {p?.posted_at ? (
        <ol className="space-y-1" data-testid="slack-picks-list">
          {p.items.map((i) => (
            <li key={i.article_id} className="flex items-start gap-2 text-xs text-[#C9CED6]" data-testid={`slack-pick-${i.n}`}>
              <span className="w-4 shrink-0 font-mono text-[#8B95A2]">{i.n}</span>
              <span className="flex-1 line-clamp-1">{i.title}</span>
              <span className={`shrink-0 font-mono ${i.votes ? "text-emerald-400" : "text-[#5B6470]"}`}>{i.votes ? `+${i.votes} boost` : "0"}</span>
            </li>
          ))}
          <li className="pt-1 font-mono text-[11px] text-[#8B95A2]" data-testid="slack-picks-meta">Posted {timeAgo(p.posted_at)} to #{p.channel_name}{p.checked_at ? ` · reactions read ${timeAgo(p.checked_at)}` : ""}</li>
        </ol>
      ) : <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="slack-picks-meta">No picks posted yet</p>}
      <Leaderboard />
      <div className="flex flex-wrap items-center justify-between gap-2 pt-1" data-testid="picks-shoutout">
        <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="shoutout-last">
          Picks of the month · 1st of each month, 09:00 UTC{p?.last_shoutout_at ? ` · last: ${p.last_shoutout_name} for ${p.last_shoutout_label}, ${timeAgo(p.last_shoutout_at)}` : ""}
        </p>
        <Button size="sm" variant="outline" disabled={!hasChannel || shout.isPending} onClick={() => shout.mutate()} className={btn} data-testid="btn-slack-shoutout">{shout.isPending ? "Posting…" : "Post shout-out now"}</Button>
      </div>
    </div>
  );
}

function Leaderboard() {
  const q = useQuery({ queryKey: ["admin-leaderboard"], queryFn: () => apiGet<LeaderRow[]>("/admin/slack/leaderboard?days=7") });
  const rows = q.data ?? [];
  return (
    <div className="mt-3 rounded border border-[#1E242E] p-3" data-testid="picks-leaderboard">
      <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">Picks leaderboard · last 7 days</p>
      {rows.length === 0 ? (
        <p className="mt-2 text-xs text-[#8B95A2]" data-testid="leaderboard-empty">No teammate has reacted to a pick this week yet. Rankings show the reader clicks each person's picks earned.</p>
      ) : (
        <ol className="mt-2 space-y-1.5">
          {rows.map((r, i) => (
            <li key={r.slack_user_id} className="flex items-baseline gap-2 text-xs" data-testid={`leader-${i + 1}`}>
              <span className={`w-4 font-mono ${i === 0 ? "text-amber-400" : "text-[#8B95A2]"}`}>{i + 1}</span>
              <span className="flex-1 truncate text-[#F1F3F5]">
                {r.name}
                {r.badges.map((b) => (
                  <span key={b} title={`Top picker of ${b}`} className="ml-1.5 inline-flex items-center gap-0.5 rounded-full border border-amber-400/40 bg-amber-400/10 px-1.5 py-px align-middle font-mono text-[9px] uppercase tracking-wide text-amber-300" data-testid={`picker-badge-${r.slack_user_id}-${b.replace(" ", "-")}`}>
                    <Star className="size-2.5" /> Top picker · {b}
                  </span>
                ))}
                {r.best_story && <span className="text-[#5B6470]"> · best: {r.best_story}</span>}
              </span>
              <span className="shrink-0 font-mono text-[#C9CED6]">{r.picks} pick{r.picks === 1 ? "" : "s"} · {r.in_briefings} slots</span>
              <span className="w-16 shrink-0 text-right font-mono text-emerald-400">{r.clicks} click{r.clicks === 1 ? "" : "s"}</span>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ HubSpot CRM profiles

export function HubSpotPanel() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-hubspot"], queryFn: () => apiGet<HubSpotStatus>("/admin/hubspot") });
  const run = useMutation({
    mutationFn: () => apiPost<HubSpotStatus>("/admin/hubspot/enrich", {}),
    onSuccess: (st) => { qc.setQueryData(["admin-hubspot"], st); toast.success(`Checked ${st.last_checked} readers · ${st.last_matched} found in HubSpot · ${st.last_filled} profiles filled`); },
    onError: (e) => toast.error(errText(e)),
  });
  const s = q.data;
  return (
    <section className="rounded-md border border-[#1E242E] bg-console p-6" data-testid="hubspot-panel">
      <p className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta"><Users className="size-3.5" /> CRM profiles · HubSpot</p>
      {q.isPending && <p className="mt-3 text-sm text-[#8B95A2]">Checking HubSpot…</p>}
      {s && !s.connected && <p className="mt-3 text-sm text-[#8B95A2]" data-testid="hubspot-not-connected">HubSpot isn't reachable right now. Reconnect it in the chat.</p>}
      {s?.connected && (
        <div className="mt-3 space-y-3">
          <p className="text-sm text-[#F1F3F5]" data-testid="hubspot-status">
            New readers whose email matches a HubSpot contact start onboarding with industry, role, seniority and starter topics already filled in from their job title and company.
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" disabled={run.isPending || s.readers_missing === 0} onClick={() => run.mutate()} className="bg-terracotta text-white hover:bg-[#B3402A]" data-testid="btn-hubspot-enrich">
              {run.isPending ? "Looking up…" : `Fill in ${s.readers_missing} incomplete profile${s.readers_missing === 1 ? "" : "s"}`}
            </Button>
          </div>
          <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="hubspot-last">
            {s.readers_enriched} profile{s.readers_enriched === 1 ? "" : "s"} filled from HubSpot
            {s.last_enrich_at ? ` · last run ${timeAgo(s.last_enrich_at)}: ${s.last_matched} of ${s.last_checked} found` : ""} · only empty fields are filled
          </p>
          <HubSpotExtras s={s} />
        </div>
      )}
    </section>
  );
}

function SourceQualityList() {
  const q = useQuery({ queryKey: ["source-quality"], queryFn: () => apiGet<SourceQuality[]>("/admin/sheets/source-quality") });
  const tone = (n: number | null) => (n === null ? "text-[#5B6470]" : n >= 60 ? "text-emerald-400" : n >= 30 ? "text-amber-400" : "text-red-400");
  return (
    <ul className="space-y-1.5" data-testid="sheets-sources-list">
      {(q.data ?? []).map((t) => (
        <li key={t.url} className="flex items-baseline gap-2 text-[11px]" data-testid={`source-quality-${t.name}`}>
          <span className={`w-10 shrink-0 font-mono text-sm font-semibold ${tone(t.score)}`}>{t.score ?? "—"}</span>
          <span className="flex-1 truncate text-[#F1F3F5]">{t.name}{t.low_since && <span className="text-red-400"> · under 20 since {shortDate(t.low_since)}, pauses after 2 weeks</span>}</span>
          <span className="shrink-0 font-mono text-[#8B95A2]">{t.in_briefings}/{t.ingested} in briefings · {t.clicks} clicks · {(t.ctr * 100).toFixed(1)}% CTR</span>
        </li>
      ))}
      <li className="pt-1 text-[11px] text-[#5B6470]">Quality (last 30 days, 0-100): half from how often its stories make briefings, half from its click rate against the average. Also written to column F of the tab.</li>
    </ul>
  );
}

// ------------------------------------------------------------------ HubSpot engagement sync + company news

function HubSpotExtras({ s }: { s: HubSpotStatus }) {
  const qc = useQueryClient();
  const set = (st: HubSpotStatus) => qc.setQueryData(["admin-hubspot"], st);
  const news = useQuery({ queryKey: ["company-news"], queryFn: () => apiGet<CompanyNewsItem[]>("/admin/hubspot/company-news") });
  const toggle = useMutation({ mutationFn: (v: boolean) => apiPut<HubSpotStatus>("/admin/hubspot/engagement", { enabled: v }), onSuccess: (st) => { set(st); toast.success(st.engagement_enabled ? "Weekly engagement notes are on" : "Weekly engagement notes are off"); }, onError: (e) => toast.error(errText(e)) });
  const log = useMutation({ mutationFn: () => apiPost<HubSpotStatus>("/admin/hubspot/engagement", {}), onSuccess: (st) => { set(st); toast.success(`Logged ${st.last_engagement_logged} engagement note${st.last_engagement_logged === 1 ? "" : "s"} in HubSpot`); }, onError: (e) => toast.error(errText(e)) });
  const dig = useMutation({ mutationFn: () => apiPost<HubSpotStatus>("/admin/hubspot/digest", {}), onSuccess: (st) => { set(st); toast.success(st.last_digest_sent ? `Sent ${st.last_digest_sent} account digest${st.last_digest_sent === 1 ? "" : "s"}` : st.last_digest_owners ? "No owner had account news this week" : "No HubSpot company has an owner yet"); }, onError: (e) => toast.error(errText(e)) });
  const digToggle = useMutation({ mutationFn: (v: boolean) => apiPut<HubSpotStatus>("/admin/hubspot/digest", { enabled: v }), onSuccess: (st) => { set(st); toast.success(st.digest_enabled ? "Account digests are on" : "Account digests are off"); }, onError: (e) => toast.error(errText(e)) });
  const [preview, setPreview] = useState(false);
  const risingToggle = useMutation({ mutationFn: (v: boolean) => apiPut<HubSpotStatus>("/admin/hubspot/rising-alerts", { enabled: v }), onSuccess: (st) => { set(st); toast.success(st.rising_alerts_enabled ? "Rising readers will post to Slack on Mondays" : "Rising reader alerts are off"); }, onError: (e) => toast.error(errText(e)) });
  const tasksToggle = useMutation({ mutationFn: (v: boolean) => apiPut<HubSpotStatus>("/admin/hubspot/tasks", { enabled: v }), onSuccess: (st) => { set(st); toast.success(st.tasks_enabled ? "Rising readers will get HubSpot follow-up tasks" : "Follow-up tasks are off"); }, onError: (e) => toast.error(errText(e)) });
  const risingPost = useMutation({ mutationFn: () => apiPost<HubSpotStatus>("/admin/hubspot/rising-alert", {}), onSuccess: (st) => { set(st); toast.success("Rising readers posted to Slack"); }, onError: (e) => toast.error(errText(e)) });
  const rank = useMutation({ mutationFn: () => apiPost<HubSpotStatus>("/admin/hubspot/engaged-list", {}), onSuccess: (st) => { set(st); toast.success(`HubSpot list has ${st.engaged_top.length} engaged reader${st.engaged_top.length === 1 ? "" : "s"}`); }, onError: (e) => toast.error(errText(e)) });
  const alerts = useMutation({ mutationFn: (v: boolean) => apiPut<HubSpotStatus>("/admin/hubspot/company-alerts", { enabled: v }), onSuccess: (st) => { set(st); toast.success(st.company_alerts_enabled ? "Company alerts will post to Slack" : "Company alerts are off"); }, onError: (e) => toast.error(errText(e)) });
  const scan = useMutation({ mutationFn: () => apiPost<HubSpotStatus>("/admin/hubspot/scan", {}), onSuccess: (st) => { set(st); void qc.invalidateQueries({ queryKey: ["company-news"] }); toast.success(`${st.last_scan_flagged} recent stor${st.last_scan_flagged === 1 ? "y mentions" : "ies mention"} your HubSpot companies`); }, onError: (e) => toast.error(errText(e)) });
  const btn = "border-[#262C36] bg-transparent text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white";
  return (
    <>
      <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="hubspot-engagement">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Engagement notes</span>{" "}
            <span className={s.engagement_enabled ? "text-emerald-400" : "text-[#8B95A2]"} data-testid="hubspot-engagement-state">{s.engagement_enabled ? "on · Mondays" : "off"}</span></p>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" disabled={toggle.isPending} onClick={() => toggle.mutate(!s.engagement_enabled)} className={btn} data-testid="btn-toggle-hubspot-engagement">{s.engagement_enabled ? "Turn off" : "Turn on"}</Button>
            <Button size="sm" variant="outline" disabled={log.isPending} onClick={() => log.mutate()} className={btn} data-testid="btn-hubspot-log-now">{log.isPending ? "Logging…" : "Log this week now"}</Button>
          </div>
        </div>
        <p className="text-[11px] text-[#8B95A2]">Each Monday, every reader who is a HubSpot contact gets a note on their record: briefings received, open rate, stories clicked and top topics, so sales sees who's engaged.</p>
        <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="hubspot-engagement-last">
          {s.last_engagement_at ? `Last run ${timeAgo(s.last_engagement_at)}: ${s.last_engagement_logged} logged of ${s.last_engagement_matched} matched readers` : "Not run yet"}
          {s.last_engagement_error && <span className="text-red-400"> · {s.last_engagement_error}</span>}
        </p>
      </div>
      <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="hubspot-engaged-list">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Most engaged readers</span> <span className="text-[#8B95A2]">· HubSpot list, top 10</span></p>
          <div className="flex gap-2">
            {s.engaged_list_url && <a href={s.engaged_list_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-md border border-[#262C36] px-2.5 py-1 text-xs text-[#F1F3F5] hover:bg-[#1E242E]" data-testid="link-engaged-list">Open list <ArrowUpRight className="size-3" /></a>}
            <Button size="sm" variant="outline" disabled={rank.isPending} onClick={() => rank.mutate()} className={btn} data-testid="btn-hubspot-engaged-list">{rank.isPending ? "Ranking…" : "Update list now"}</Button>
          </div>
        </div>
        <p className="text-[11px] text-[#8B95A2]">Updated every Monday with the engagement notes: opens + 2× clicks + "more" votes over the last 7 days. Each note also says the reader's rank, so sales knows who to call first.</p>
        {s.engaged_top.length === 0 ? (
          <p className="font-mono text-[11px] text-[#5B6470]" data-testid="engaged-empty">{s.engaged_list_at ? `No engaged HubSpot readers this week · updated ${timeAgo(s.engaged_list_at)}` : "No readers matched to HubSpot contacts have engaged yet"}</p>
        ) : (
          <ol className="space-y-1" data-testid="engaged-list">
            {s.engaged_top.map((r) => (
              <li key={r.email} className="flex items-baseline gap-2 text-xs" data-testid={`engaged-${r.rank}`}>
                <span className="w-4 font-mono text-[#8B95A2]">{r.rank}</span>
                <span className="flex-1 truncate text-[#F1F3F5]">{r.name}{r.company ? <span className="text-[#5B6470]"> · {r.company}</span> : null}</span>
                <span className="shrink-0 font-mono text-[#C9CED6]">{r.opens} opens · {r.clicks} clicks</span>
              </li>
            ))}
          </ol>
        )}
      </div>
      <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="hubspot-rising">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Rising readers</span> <span className="text-[#8B95A2]">· HubSpot list</span></p>
          {s.rising_list_url && <a href={s.rising_list_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 rounded-md border border-[#262C36] px-2.5 py-1 text-xs text-[#F1F3F5] hover:bg-[#1E242E]" data-testid="link-rising-list">Open list <ArrowUpRight className="size-3" /></a>}
        </div>
        <p className="text-[11px] text-[#8B95A2]">Readers whose engagement this week is at least double their weekly average over the previous four weeks (and at least 3). They are flagged in their weekly HubSpot note and kept in a "Rising readers" list. Updated with the engaged list.</p>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" disabled={risingToggle.isPending} onClick={() => risingToggle.mutate(!s.rising_alerts_enabled)} className={btn} data-testid="btn-toggle-rising-alerts">Slack alert {s.rising_alerts_enabled ? "on · Mondays" : "off"}</Button>
          <Button size="sm" variant="outline" disabled={risingPost.isPending || s.rising.length === 0} onClick={() => risingPost.mutate()} className={btn} data-testid="btn-rising-post-now">{risingPost.isPending ? "Posting…" : "Post to Slack now"}</Button>
          <Button size="sm" variant="outline" disabled={tasksToggle.isPending} onClick={() => tasksToggle.mutate(!s.tasks_enabled)} className={btn} data-testid="btn-toggle-rising-tasks">HubSpot tasks {s.tasks_enabled ? "on" : "off"}</Button>
          <span className="font-mono text-[10px] text-[#5B6470]" data-testid="rising-alert-last">tags each reader's company owner and creates a high-priority follow-up task for them{s.last_rising_alert_at ? ` · last posted ${timeAgo(s.last_rising_alert_at)}` : ""}{s.last_tasks_at ? ` · ${s.last_tasks_created} task${s.last_tasks_created === 1 ? "" : "s"} created ${timeAgo(s.last_tasks_at)}` : ""}</span>
        </div>
        {s.rising.length === 0 ? (
          <p className="font-mono text-[11px] text-[#5B6470]" data-testid="rising-empty">No rising readers this week</p>
        ) : (
          <ul className="space-y-1" data-testid="rising-list">
            {s.rising.map((r) => (
              <li key={r.email} className="flex items-baseline gap-2 text-xs" data-testid={`rising-${r.email}`}>
                <span className="font-mono text-emerald-400">▲ {r.jump ? `${r.jump}×` : "new"}</span>
                <span className="flex-1 truncate text-[#F1F3F5]">{r.name}{r.company ? <span className="text-[#5B6470]"> · {r.company}</span> : null}</span>
                <span className="shrink-0 font-mono text-[#C9CED6]">{r.score} this week vs {r.baseline}/wk</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <OwnersSection />
      <DigestPreviewDialog open={preview} onClose={() => setPreview(false)} />
      <TaskOutcomes />
      <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="hubspot-digest">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Account news digest</span>{" "}
            <span className={s.digest_enabled ? "text-emerald-400" : "text-[#8B95A2]"} data-testid="hubspot-digest-state">{s.digest_enabled ? "on · Mondays" : "off"}</span></p>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" disabled={digToggle.isPending} onClick={() => digToggle.mutate(!s.digest_enabled)} className={btn} data-testid="btn-toggle-digest">{s.digest_enabled ? "Turn off" : "Turn on"}</Button>
            <Button size="sm" variant="outline" onClick={() => setPreview(true)} className={btn} data-testid="btn-digest-preview">Preview</Button>
            <Button size="sm" variant="outline" disabled={dig.isPending} onClick={() => dig.mutate()} className={btn} data-testid="btn-digest-now">{dig.isPending ? "Sending…" : "Send now"}</Button>
          </div>
        </div>
        <p className="text-[11px] text-[#8B95A2]">Each HubSpot company owner gets an email of the last 7 days' stories about the companies they own. Owners with no news get nothing.</p>
        <p className="font-mono text-[11px] text-[#8B95A2]" data-testid="hubspot-digest-last">
          {s.last_digest_at ? `Last run ${timeAgo(s.last_digest_at)}: ${s.last_digest_sent} sent · ${s.last_digest_with_news} of ${s.last_digest_owners} owners had news` : "Not run yet"}
        </p>
      </div>
      <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="hubspot-company-news">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Company news watch</span> <span className="text-[#8B95A2]">· {s.companies_watched} compan{s.companies_watched === 1 ? "y" : "ies"}</span></p>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" disabled={alerts.isPending} onClick={() => alerts.mutate(!s.company_alerts_enabled)} className={btn} data-testid="btn-toggle-company-alerts">
              Slack alerts {s.company_alerts_enabled ? "on" : "off"}
            </Button>
            <Button size="sm" variant="outline" disabled={scan.isPending} onClick={() => scan.mutate()} className={btn} data-testid="btn-hubspot-scan">{scan.isPending ? "Scanning…" : "Scan now"}</Button>
          </div>
        </div>
        <p className="text-[11px] text-[#8B95A2]">Stories that mention a HubSpot company are flagged before each morning build and moved up for readers who work there. New stories about key companies (HubSpot target accounts, or any company a reader works at) are posted to the Slack channel, naming the readers there. AI also checks each story for deal risk (layoffs, leadership change, lawsuits…). If the company has an open deal, its owner gets an email and a Slack tag.</p>
        {(news.data ?? []).length === 0 ? (
          <p className="font-mono text-[11px] text-[#5B6470]" data-testid="company-news-empty">{s.last_scan_at ? `No recent stories mention your companies · scanned ${timeAgo(s.last_scan_at)}` : "Not scanned yet"}</p>
        ) : (
          <ul className="space-y-1.5" data-testid="company-news-list">
            {(news.data ?? []).map((n) => (
              <li key={n.article_id} className="text-xs" data-testid={`company-news-${n.article_id}`}>
                <span className="mr-1.5 rounded bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">{n.companies.map((c) => c.name).join(", ")}</span>
                {n.at_risk && (
                  <span className={`mr-1.5 rounded px-1.5 py-0.5 font-mono text-[10px] uppercase ${n.risk_level === "high" ? "bg-red-500/20 text-red-300" : "bg-orange-500/20 text-orange-300"}`} data-testid={`deal-risk-${n.article_id}`}>
                    deal risk · {(n.risk_kind ?? "").replace("_", " ")}
                  </span>
                )}
                <span className="text-[#F1F3F5]">{n.title}</span>
                <span className="text-[#5B6470]"> · {n.source}{n.readers_at_company ? ` · boosted for ${n.readers_at_company} reader${n.readers_at_company === 1 ? "" : "s"}` : ""}</span>
                {n.at_risk && <span className="block text-[11px] text-red-300/80">{n.risk_reason} · open deals: {n.risk_deals.join(", ")}</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  );
}

function SuggestionsList() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["source-suggestions"], queryFn: () => apiGet<SourceSuggestion[]>("/admin/sheets/suggestions") });
  const gen = useMutation({
    mutationFn: () => apiPost<{ suggested: number; basis: string }>("/admin/sheets/suggestions", {}),
    onSuccess: (r) => { void qc.invalidateQueries({ queryKey: ["source-suggestions"] }); toast.success(r.suggested ? `${r.suggested} working feeds suggested from your ${r.basis}` : "The AI's ideas didn't pass the feed check. Try again"); },
    onError: (e) => toast.error(errText(e)),
  });
  const add = useMutation({
    mutationFn: (v: { id: string; trial: boolean }) => apiPost<SourceSuggestion>(`/admin/sheets/suggestions/${v.id}/add?trial=${v.trial}`, {}),
    onSuccess: (r) => {
      for (const k of [["source-suggestions"], ["source-trials"], ["admin-sheets"]]) void qc.invalidateQueries({ queryKey: k });
      toast.success(r.status === "trial" ? `${r.name} is on a 1-week trial and feeds the next ingest` : `${r.name} added; the next ingest starts pulling it`);
    },
    onError: (e) => toast.error(errText(e)),
  });
  const rows = (q.data ?? []).slice(0, 8);
  return (
    <div className="mt-2 rounded border border-[#1E242E] p-3" data-testid="source-suggestions">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#8B95A2]">AI source suggestions</p>
        <Button size="sm" variant="outline" disabled={gen.isPending} onClick={() => gen.mutate()} className="h-7 border-[#262C36] bg-transparent text-xs text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white" data-testid="btn-suggest-sources">
          {gen.isPending ? "Finding feeds…" : "Suggest sources"}
        </Button>
      </div>
      <p className="mt-1 text-[11px] text-[#5B6470]">Feeds like your best-scoring sources. Each is checked to make sure it actually returns stories, and is also listed on the "Source suggestions" tab.</p>
      {rows.length > 0 && (
        <ul className="mt-2 space-y-2">
          {rows.map((r) => (
            <li key={r.id} className="flex items-start gap-2 text-xs" data-testid={`suggestion-${r.id}`}>
              <span className="flex-1">
                <span className="text-[#F1F3F5]">{r.name}</span> <span className="font-mono text-[10px] text-[#5B6470]">{r.stories} stories{r.similar_to ? ` · like ${r.similar_to}` : ""}</span>
                <span className="block text-[11px] text-[#8B95A2]">{r.why}</span>
              </span>
              {r.status !== "suggested" ? (
                <span className="shrink-0 font-mono text-[10px] text-emerald-400" data-testid={`suggestion-status-${r.id}`}>{r.status === "trial" ? "on trial" : r.status}</span>
              ) : (
                <span className="flex shrink-0 gap-1">
                  <Button size="sm" disabled={add.isPending} onClick={() => add.mutate({ id: r.id, trial: true })} className="h-6 bg-terracotta px-2 text-[11px] text-white hover:bg-[#B3402A]" data-testid={`btn-trial-suggestion-${r.id}`}>Try 1 week</Button>
                  <Button size="sm" variant="outline" disabled={add.isPending} onClick={() => add.mutate({ id: r.id, trial: false })} className="h-6 border-[#262C36] bg-transparent px-2 text-[11px] text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white" data-testid={`btn-add-suggestion-${r.id}`}>Add</Button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function TrialsList() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["source-trials"], queryFn: () => apiGet<SourceTrial[]>("/admin/sheets/trials") });
  const decide = useMutation({
    mutationFn: (v: { id: string; d: "keep" | "drop" }) => apiPost<{ status: string }>(`/admin/sheets/trials/${v.id}/${v.d}`, {}),
    onSuccess: (r) => { for (const k of [["source-trials"], ["source-suggestions"], ["admin-sheets"]]) void qc.invalidateQueries({ queryKey: k }); toast.success(r.status === "kept" ? "Kept as a team source" : "Dropped; it's marked in the sheet"); },
    onError: (e) => toast.error(errText(e)),
  });
  const rows = q.data ?? [];
  if (!rows.length) return null;
  return (
    <div className="rounded border border-amber-500/30 p-3" data-testid="source-trials">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-amber-300">Source trials · 1 week</p>
        <AutoTrialToggle />
      </div>
      <p className="mt-1 text-[11px] text-[#5B6470]">When a week is up, the next ingest keeps feeds scoring 40+ and drops the rest, then posts the result to Slack. Decide earlier with Keep / Drop.</p>
      <ul className="mt-2 space-y-2">
        {rows.map((t) => (
          <li key={t.id} className="flex flex-wrap items-center gap-2 text-xs" data-testid={`trial-${t.id}`}>
            <span className="flex-1">
              <span className="text-[#F1F3F5]">{t.name}</span>{" "}
              <span className={`font-mono text-[10px] ${t.ended ? "text-amber-300" : "text-[#5B6470]"}`} data-testid={`trial-state-${t.id}`}>
                {t.ended ? "trial over · decide" : `until ${shortDate(t.trial_until)}`}{!t.active && " · not active yet"}
              </span>
              <span className="block font-mono text-[10px] text-[#8B95A2]">{t.ingested} stories · {t.in_briefings} in briefings · {t.clicks} clicks · score {t.score ?? "—"}</span>
            </span>
            <Button size="sm" disabled={decide.isPending} onClick={() => decide.mutate({ id: t.id, d: "keep" })} className="h-6 bg-emerald-600 px-2 text-[11px] text-white hover:bg-emerald-700" data-testid={`btn-keep-${t.id}`}>Keep</Button>
            <Button size="sm" variant="outline" disabled={decide.isPending} onClick={() => decide.mutate({ id: t.id, d: "drop" })} className="h-6 border-[#262C36] bg-transparent px-2 text-[11px] text-[#F1F3F5] hover:bg-[#1E242E] hover:text-white" data-testid={`btn-drop-${t.id}`}>Drop</Button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function OwnersSection() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["hubspot-companies"], queryFn: () => apiGet<CompaniesOut>("/admin/hubspot/companies") });
  const assign = useMutation({
    mutationFn: (v: { company: string; owner: string }) => apiPut<CompaniesOut>(`/admin/hubspot/companies/${v.company}/owner`, { owner_id: v.owner }),
    onSuccess: (d) => { qc.setQueryData(["hubspot-companies"], d); toast.success("Owner set in HubSpot; they'll get the Monday account digest"); },
    onError: (e) => toast.error(errText(e)),
  });
  const d = q.data;
  const unowned = d?.companies.filter((c) => !c.owner_id).length ?? 0;
  return (
    <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="hubspot-owners">
      <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Company owners</span> <span className={unowned ? "text-amber-400" : "text-[#8B95A2]"}>· {unowned} without an owner</span></p>
      <p className="text-[11px] text-[#8B95A2]">Account digests only go to company owners. Set one here and it's saved in HubSpot.</p>
      {q.isError && <p className="text-xs text-red-400">{errText(q.error)}</p>}
      <ul className="space-y-1.5">
        {(d?.companies ?? []).slice(0, 12).map((c) => (
          <li key={c.id} className="flex items-center gap-2 text-xs" data-testid={`company-owner-${c.id}`}>
            <span className="flex-1 truncate text-[#F1F3F5]">
              {c.name}{c.target && <span className="ml-1 font-mono text-[10px] text-amber-300">target</span>}
              {!c.owner_id && c.suggested_owner_id && (
                <span className="block text-[10px] text-[#8B95A2]" data-testid={`owner-suggestion-${c.id}`}>
                  Suggested: <span className="text-[#F1F3F5]">{c.suggested_owner_name}</span> · {c.suggested_reason}{" "}
                  <button type="button" disabled={assign.isPending} onClick={() => assign.mutate({ company: c.id, owner: c.suggested_owner_id! })}
                    className="ml-1 rounded border border-emerald-500/40 px-1.5 text-emerald-300 transition-colors hover:bg-emerald-500/10" data-testid={`btn-accept-owner-${c.id}`}>Accept</button>
                </span>
              )}
            </span>
            <Select value={c.owner_id ?? ""} onValueChange={(v: string) => v && v !== c.owner_id && assign.mutate({ company: c.id, owner: v })}>
              <SelectTrigger className="h-7 w-44 border-[#262C36] bg-transparent text-xs text-[#F1F3F5]" data-testid={`select-owner-${c.id}`}>
                <SelectValue placeholder="Assign owner">{() => c.owner_name ?? "Assign owner"}</SelectValue>
              </SelectTrigger>
              <SelectContent>
                {(d?.owners ?? []).map((o) => <SelectItem key={o.id} value={o.id} data-testid={`owner-option-${o.id}`}>{o.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </li>
        ))}
      </ul>
    </div>
  );
}

function DigestPreviewDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const q = useQuery({ queryKey: ["digest-preview"], queryFn: () => apiGet<DigestPreview[]>("/admin/hubspot/digest-preview"), enabled: open, staleTime: 0 });
  const [i, setI] = useState(0);
  const p = q.data?.[i];
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-3xl" data-testid="digest-preview-dialog">
        <DialogHeader>
          <DialogTitle>Account digest preview</DialogTitle>
          <DialogDescription>What each owner would get if it went out now. Monday's uses the 7 days before it.</DialogDescription>
        </DialogHeader>
        {q.isPending && <p className="text-sm text-muted-foreground">Building previews…</p>}
        {q.isError && <p className="text-sm text-red-600">{errText(q.error)}</p>}
        {q.data?.length === 0 && <p className="text-sm text-muted-foreground" data-testid="digest-preview-empty">No owner has account news right now. Assign owners, or wait for stories that mention their companies.</p>}
        {p && (
          <div className="space-y-2">
            <div className="flex flex-wrap gap-1.5">
              {q.data!.map((x, k) => (
                <Button key={x.email} size="sm" variant={k === i ? "default" : "outline"} onClick={() => setI(k)} className="h-7 text-xs" data-testid={`digest-preview-owner-${k}`}>{x.owner_name} · {x.stories}</Button>
              ))}
            </div>
            <p className="text-xs text-muted-foreground" data-testid="digest-preview-subject">To {p.email} · “{p.subject}”</p>
            <iframe title="digest preview" srcDoc={p.html} sandbox="" className="h-[60vh] w-full rounded border" data-testid="digest-preview-frame" />
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function AutoTrialToggle() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin-sheets"], queryFn: () => apiGet<SheetsStatus>("/admin/sheets") });
  const t = useMutation({ mutationFn: (v: boolean) => apiPut<SheetsStatus>("/admin/sheets/auto-trials", { enabled: v }), onSuccess: (st) => { qc.setQueryData(["admin-sheets"], st); toast.success(st.auto_trials ? "Trials are decided automatically" : "You'll decide trials yourself"); }, onError: (e) => toast.error(errText(e)) });
  const on = q.data?.auto_trials ?? true;
  return (
    <button type="button" disabled={t.isPending} onClick={() => t.mutate(!on)} className="rounded border border-[#262C36] px-2 py-0.5 font-mono text-[10px] text-[#C9CED6] transition-colors hover:bg-[#1E242E]" data-testid="btn-toggle-auto-trials">
      auto decide {on ? "on" : "off"}
    </button>
  );
}

function TaskOutcomes() {
  const q = useQuery({ queryKey: ["task-outcomes"], queryFn: () => apiGet<TaskOutcomesOut>("/admin/hubspot/task-outcomes") });
  const d = q.data;
  const pct = (x: number | null | undefined) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);
  return (
    <div className="space-y-2 border-t border-[#1E242E] pt-3" data-testid="hubspot-task-outcomes">
      <p className="text-sm text-[#F1F3F5]"><span className="font-semibold">Follow-up task outcomes</span> <span className="text-[#8B95A2]">· last 60 days</span></p>
      {q.isError && <p className="text-xs text-red-400">{errText(q.error)}</p>}
      {d && d.total === 0 && <p className="font-mono text-[11px] text-[#5B6470]" data-testid="task-outcomes-empty">No follow-up tasks yet. They're created when a HubSpot reader starts rising.</p>}
      {d && d.total > 0 && (
        <>
          <div className="flex flex-wrap gap-4 font-mono text-[11px]" data-testid="task-outcomes-summary">
            <span className="text-[#C9CED6]">{d.completed}/{d.total} completed</span>
            <span className="text-emerald-400">stayed engaged when followed up: {pct(d.stayed_when_completed)}</span>
            <span className="text-[#8B95A2]">when not: {pct(d.stayed_when_open)}</span>
          </div>
          <ul className="space-y-1">
            {d.tasks.slice(0, 10).map((t) => (
              <li key={t.task_id} className="flex items-baseline gap-2 text-xs" data-testid={`task-outcome-${t.task_id}`}>
                <span className={`w-20 shrink-0 font-mono text-[10px] ${t.completed ? "text-emerald-400" : "text-amber-300"}`}>{t.completed ? "done" : t.status.toLowerCase().replace("_", " ")}</span>
                <span className="flex-1 truncate text-[#F1F3F5]">{t.reader}{t.owner ? <span className="text-[#5B6470]"> · {t.owner}</span> : null}</span>
                <span className="shrink-0 font-mono text-[#C9CED6]">{t.score_at_task} → {t.score_now}</span>
                <span className={`w-24 shrink-0 text-right font-mono text-[10px] ${t.stayed_engaged ? "text-emerald-400" : "text-red-400"}`}>{t.stayed_engaged ? "still engaged" : "cooled off"}</span>
              </li>
            ))}
          </ul>
          <p className="text-[11px] text-[#5B6470]">"Still engaged" = this week's engagement is at least half of the week that made them rising.</p>
        </>
      )}
    </div>
  );
}

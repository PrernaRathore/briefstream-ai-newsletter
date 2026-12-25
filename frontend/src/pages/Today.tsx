import { useMemo, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Clock } from "lucide-react";
import StoryCard from "@/components/StoryCard";
import { apiGet } from "@/lib/api";
import type { Briefing, TodayResponse, Urgency } from "@/lib/types";
import { formatDateLong, useMe } from "@/lib/hooks";
import { cn } from "@/lib/utils";

const FILTERS: { key: "all" | Urgency; label: string }[] = [
  { key: "all", label: "All" },
  { key: "breaking", label: "Breaking" },
  { key: "significant", label: "Significant" },
  { key: "background", label: "Background" },
];

export function BriefingBody({ briefing }: { briefing: Briefing }) {
  const { data: me } = useMe();
  const [filter, setFilter] = useState<"all" | Urgency>("all");
  const stories = useMemo(
    () => briefing.stories.filter((s) => filter === "all" || (s.article.urgency ?? "background") === filter),
    [briefing, filter],
  );
  const totalRead = briefing.stories.reduce((n, s) => n + (s.article.read_time_min || 2), 0);
  return (
    <div className="mx-auto grid max-w-6xl gap-10 px-4 py-8 sm:px-6 md:py-12 lg:grid-cols-[1fr_220px]">
      <div>
        <header className="border-b-2 border-ink pb-6" data-testid="briefing-masthead">
          <p className="font-mono text-xs uppercase tracking-[0.12em] text-terracotta">
            {formatDateLong(briefing.date)}
          </p>
          <h1 className="mt-3 font-heading text-3xl leading-tight font-semibold tracking-tight sm:text-[40px]" data-testid="briefing-subject">
            {briefing.subject}
          </h1>
          <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <span>
              Curated for {me?.name?.split(" ")[0] || "you"} · {(me?.job_role ?? "").replace(/-/g, " ")}
              {me?.industry ? ` in ${me.industry.replace(/-/g, " ")}` : ""}
            </span>
            <span className="inline-flex items-center gap-1"><Clock className="size-3.5" /> {totalRead} min total</span>
            <span data-testid="briefing-story-count">{briefing.stories.length} stories</span>
          </p>
        </header>
        <div className="sticky top-14 z-20 -mx-1 flex gap-1 overflow-x-auto border-b border-border bg-paper/90 px-1 py-3 backdrop-blur" data-testid="urgency-filter">
          {FILTERS.map((f) => (
            <button
              key={f.key}
              type="button"
              onClick={() => setFilter(f.key)}
              className={cn(
                "rounded-full px-3 py-1 text-sm transition-colors duration-150",
                filter === f.key ? "bg-ink text-paper" : "text-muted-foreground hover:bg-bone hover:text-ink",
              )}
              data-testid={`filter-${f.key}`}
            >
              {f.label}
            </button>
          ))}
        </div>
        <div data-testid="story-list">
          {stories.map((s, i) => (
            <StoryCard key={s.article.id} story={s} briefingId={briefing.id} index={i} />
          ))}
          {stories.length === 0 && <p className="py-12 text-muted-foreground" data-testid="filter-empty">No {filter} stories in this edition.</p>}
        </div>
      </div>
      <aside className="hidden lg:block">
        <div className="sticky top-24" data-testid="briefing-index">
          <p className="mb-3 font-mono text-[11px] uppercase tracking-[0.1em] text-muted-foreground">In this edition</p>
          <ol className="space-y-2.5 border-l border-border pl-4">
            {briefing.stories.map((s) => (
              <li key={s.article.id}>
                <a href={`#story-${s.position}`} className="line-clamp-2 text-[13px] leading-snug text-muted-foreground transition-colors hover:text-terracotta">
                  {s.article.title}
                </a>
              </li>
            ))}
          </ol>
        </div>
      </aside>
    </div>
  );
}

function Skeleton() {
  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-12 sm:px-6" data-testid="briefing-loading">
      <div className="h-4 w-48 animate-pulse rounded bg-muted" />
      <div className="h-10 w-3/4 animate-pulse rounded bg-muted" />
      {[0, 1, 2].map((i) => (
        <div key={i} className="space-y-3 border-b border-border py-6">
          <div className="h-6 w-2/3 animate-pulse rounded bg-muted" />
          <div className="h-16 animate-pulse rounded bg-muted/70" />
        </div>
      ))}
      <p className="font-mono text-xs text-muted-foreground">Selecting your eight stories and writing personal notes…</p>
    </div>
  );
}

export default function Today() {
  const q = useQuery({ queryKey: ["today"], queryFn: () => apiGet<TodayResponse>("/briefings/today"), retry: 1 });
  if (q.isPending) return <Skeleton />;
  if (q.isError) {
    return <p className="mx-auto max-w-3xl px-6 py-16 text-muted-foreground" data-testid="today-error">Today's edition couldn't load. Refresh to try again.</p>;
  }
  if (!q.data.briefing) {
    return (
      <div className="mx-auto max-w-2xl px-6 py-20 text-center" data-testid="today-warming">
        <p className="font-mono text-xs uppercase tracking-[0.12em] text-terracotta">Edition in preparation</p>
        <h1 className="mt-3 font-heading text-3xl font-semibold">The newsroom engine is still reading.</h1>
        <p className="mt-3 text-muted-foreground">
          Not enough significant stories have been scored yet. The pipeline runs every two hours — check back soon.
        </p>
      </div>
    );
  }
  return <BriefingBody briefing={q.data.briefing} />;
}

export function BriefingView() {
  const { id } = useParams();
  const q = useQuery({ queryKey: ["briefing", id], queryFn: () => apiGet<Briefing>(`/briefings/${id}`), enabled: !!id });
  return (
    <>
      <div className="mx-auto max-w-6xl px-4 pt-6 sm:px-6">
        <Link to="/archive" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-ink" data-testid="back-to-archive">
          <ArrowLeft className="size-4" /> Archive
        </Link>
      </div>
      {q.isPending ? <Skeleton /> : q.isError ? (
        <p className="mx-auto max-w-3xl px-6 py-16 text-muted-foreground" data-testid="briefing-error">This edition isn't available.</p>
      ) : <BriefingBody briefing={q.data} />}
    </>
  );
}

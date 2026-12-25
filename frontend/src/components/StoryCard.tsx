import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, ThumbsDown, ThumbsUp, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { apiPost } from "@/lib/api";
import type { Story, Urgency } from "@/lib/types";
import { timeAgo } from "@/lib/hooks";
import { cn } from "@/lib/utils";

const URGENCY_STYLE: Record<Urgency, string> = {
  breaking: "bg-[#FEF2F2] text-[#991B1B]",
  significant: "bg-[#F0FDF4] text-[#166534]",
  background: "bg-[#F8FAFC] text-[#334155]",
};

export function UrgencyBadge({ urgency }: { urgency: Urgency | null }) {
  const u = urgency ?? "background";
  return (
    <span
      className={cn("inline-flex items-center gap-1 rounded-sm px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-[0.08em]", URGENCY_STYLE[u])}
      data-testid="story-urgency-badge"
    >
      {u === "breaking" && <span className="size-1.5 rounded-full bg-[#DC2626] animate-pulse-glow" />}
      {u}
    </span>
  );
}

export default function StoryCard({ story, briefingId, index }: { story: Story; briefingId: string; index: number }) {
  const a = story.article;
  const qc = useQueryClient();
  const [voted, setVoted] = useState<"more" | "less" | null>(null);
  const fb = useMutation({
    mutationFn: (value: "more" | "less") => apiPost(`/briefings/${briefingId}/feedback`, { article_id: a.id, value }),
    onSuccess: (_d, value) => {
      setVoted(value);
      toast.success(value === "more" ? "Noted — more like this." : "Noted — fewer like this.");
      void qc.invalidateQueries({ queryKey: ["me-stats"] });
    },
    onError: () => toast.error("Couldn't record feedback"),
  });

  return (
    <article
      id={`story-${story.position}`}
      className="group animate-rise border-b border-border py-8 first:pt-2"
      style={{ animationDelay: `${index * 60}ms` }}
      data-testid={`story-card-${story.position}`}
    >
      <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="font-mono text-xs text-muted-foreground">{String(story.position).padStart(2, "0")}</span>
        <UrgencyBadge urgency={a.urgency} />
        <span className="font-mono text-[11px] uppercase tracking-[0.08em] text-terracotta" data-testid="story-topic">
          {a.topic_label || a.topic}
        </span>
        <span className="text-xs text-muted-foreground" data-testid="story-meta">
          {a.source} · {a.read_time_min} min read · {timeAgo(a.published_at)}
        </span>
        {a.significance_score != null && (
          <span className="ml-auto font-mono text-[11px] text-muted-foreground" data-testid="story-significance">
            sig {a.significance_score}/100
          </span>
        )}
      </div>
      <h2 className="font-heading text-xl leading-snug font-semibold text-ink transition-[color,transform] duration-200 group-hover:-translate-y-px group-hover:text-terracotta sm:text-2xl">
        <a
          href={`/api/track/click/${briefingId}/${a.id}`}
          target="_blank"
          rel="noopener noreferrer"
          data-testid="story-title-link"
        >
          {a.title}
        </a>
      </h2>
      <p className="mt-3 max-w-[700px] text-base leading-[1.7] text-[#2E3338]" data-testid="story-summary">
        {a.summary}
      </p>
      {story.why && (
        <div
          className="mt-4 flex max-w-[700px] items-start gap-2.5 rounded-r-sm border-l-2 border-terracotta bg-[#F4F1EA] p-3.5 text-sm italic text-[#1E2226]"
          data-testid="story-why"
        >
          <Sparkles className="mt-0.5 size-4 shrink-0 text-terracotta not-italic" />
          <span>
            <span className="not-italic font-semibold">Why this matters for you: </span>
            {story.why}
          </span>
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <a
          href={`/api/track/click/${briefingId}/${a.id}`}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-sm font-semibold text-terracotta transition-transform duration-100 hover:underline active:scale-[0.98]"
          data-testid="story-read-full"
        >
          Read the full story <ArrowUpRight className="size-4" />
        </a>
        <div className="ml-auto flex items-center gap-1">
          <span className="mr-1 text-xs text-muted-foreground">Relevant?</span>
          {(["more", "less"] as const).map((v) => (
            <button
              key={v}
              type="button"
              disabled={fb.isPending || voted !== null}
              onClick={() => fb.mutate(v)}
              className={cn(
                "rounded-sm border border-border p-1.5 text-muted-foreground transition-[background-color,color,transform] duration-150 hover:bg-bone hover:text-ink active:scale-95 disabled:opacity-50",
                voted === v && "border-ink bg-ink text-paper disabled:opacity-100",
              )}
              aria-label={v === "more" ? "More like this" : "Less like this"}
              data-testid={`story-feedback-${v}`}
            >
              {v === "more" ? <ThumbsUp className="size-3.5" /> : <ThumbsDown className="size-3.5" />}
            </button>
          ))}
        </div>
      </div>
    </article>
  );
}

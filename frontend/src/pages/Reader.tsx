import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowUpRight, Mail } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiGet, apiPatch } from "@/lib/api";
import { formatDateLong, pct, useMe, useTaxonomy } from "@/lib/hooks";
import type { BriefingRef, MeStats, Profile, ProfileUpdate } from "@/lib/types";
import { OptionSelect, TopicMesh } from "@/pages/Onboarding";

export function Archive() {
  const q = useQuery({ queryKey: ["archive"], queryFn: () => apiGet<BriefingRef[]>("/briefings") });
  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 md:py-14">
      <p className="font-mono text-xs uppercase tracking-[0.12em] text-terracotta">Back issues</p>
      <h1 className="mt-3 font-heading text-4xl font-semibold tracking-tight">Your archive</h1>
      <div className="mt-8 divide-y divide-border border-y border-border" data-testid="archive-list">
        {q.isPending && <p className="py-8 text-muted-foreground">Loading editions…</p>}
        {q.isError && <p className="py-8 text-muted-foreground">The archive couldn't load right now.</p>}
        {q.data?.length === 0 && <p className="py-8 text-muted-foreground" data-testid="archive-empty">Your first edition will appear here.</p>}
        {q.data?.map((b) => (
          <Link
            key={b.id}
            to={`/briefings/${b.id}`}
            className="group flex items-center gap-6 py-5 transition-colors hover:bg-bone/50"
            data-testid={`archive-item-${b.date}`}
          >
            <span className="w-28 shrink-0 font-mono text-xs text-muted-foreground">{b.date}</span>
            <span className="flex-1">
              <span className="block font-heading text-lg font-semibold leading-snug group-hover:text-terracotta">{b.subject}</span>
              <span className="mt-1 block text-xs text-muted-foreground">
                {formatDateLong(b.date)} · {b.story_count} stories · {b.status === "sent" ? "emailed" : "in-app"}
              </span>
            </span>
            <ArrowUpRight className="size-4 text-muted-foreground transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5" />
          </Link>
        ))}
      </div>
    </div>
  );
}

function SettingsForm({ me }: { me: Profile }) {
  const { data: tax } = useTaxonomy();
  const qc = useQueryClient();
  const stats = useQuery({ queryKey: ["me-stats"], queryFn: () => apiGet<MeStats>("/me/stats") });
  const [name, setName] = useState(me.name ?? "");
  const [industry, setIndustry] = useState(me.industry ?? "");
  const [jobRole, setJobRole] = useState(me.job_role ?? "");
  const [seniority, setSeniority] = useState(me.seniority ?? "");
  const [topics, setTopics] = useState<string[]>(me.topics);
  const [keywords, setKeywords] = useState(me.keywords.join(", "));
  useEffect(() => setTopics(me.topics), [me.topics]);

  const save = useMutation({
    mutationFn: (body: ProfileUpdate) => apiPatch<Profile>("/me", body),
    onSuccess: (p) => {
      qc.setQueryData(["me"], p);
      toast.success("Interests updated — tomorrow's edition will reflect them.");
    },
    onError: () => toast.error("Couldn't save. Pick at least 3 topics."),
  });
  const toggle = (slug: string) => setTopics((t) => (t.includes(slug) ? t.filter((x) => x !== slug) : [...t, slug]));

  const s = stats.data;
  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 md:py-14">
      <p className="font-mono text-xs uppercase tracking-[0.12em] text-terracotta">Calibrate your edition</p>
      <h1 className="mt-3 font-heading text-4xl font-semibold tracking-tight">Interests & reading profile</h1>

      <section className="mt-8 grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-4" data-testid="reader-stats">
        {[
          ["Editions received", s?.briefings_received ?? "—"],
          ["Open rate", s ? pct(s.open_rate, 0) : "—"],
          ["Stories clicked", s?.clicks ?? "—"],
          ["Clicks / edition", s ? (s.ctr).toFixed(2) : "—"],
        ].map(([l, v]) => (
          <div key={String(l)} className="bg-white p-5">
            <p className="font-heading text-3xl font-semibold">{v}</p>
            <p className="mt-1 text-xs text-muted-foreground">{l}</p>
          </div>
        ))}
      </section>
      {s && s.top_topics.length > 0 && (
        <p className="mt-3 text-sm text-muted-foreground" data-testid="reader-top-topics">
          You read most about: {s.top_topics.map((t) => t.topic.replace(/-/g, " ")).join(", ")}.
        </p>
      )}

      <section className="mt-10 grid gap-5 rounded-md border border-border bg-white p-6 sm:grid-cols-2 lg:grid-cols-4">
        <div className="space-y-1.5">
          <Label htmlFor="name">Display name</Label>
          <Input id="name" value={name} onChange={(e) => setName(e.target.value)} data-testid="input-name" />
        </div>
        <OptionSelect id="industry" label="Industry" value={industry} options={tax?.industries ?? []} onChange={setIndustry} />
        <OptionSelect id="job-role" label="Role" value={jobRole} options={tax?.job_roles ?? []} onChange={setJobRole} />
        <OptionSelect id="seniority" label="Seniority" value={seniority} options={tax?.seniority ?? []} onChange={setSeniority} />
      </section>

      <section className="mt-8">
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="font-heading text-2xl font-semibold">Topics</h2>
          <span className="font-mono text-xs text-muted-foreground" data-testid="topic-count">Following {topics.length}</span>
        </div>
        <TopicMesh topics={tax?.topics ?? []} selected={topics} onToggle={toggle} />
      </section>

      <section className="mt-8 max-w-xl space-y-1.5">
        <Label htmlFor="keywords">Watch keywords</Label>
        <Input id="keywords" value={keywords} onChange={(e) => setKeywords(e.target.value)} className="bg-white" data-testid="input-keywords" />
      </section>

      <div className="mt-8 flex flex-wrap items-center justify-between gap-4 border-t border-border pt-6">
        <p className="inline-flex items-center gap-2 text-sm text-muted-foreground">
          <Mail className="size-4" /> Delivered to {me.email ?? "your account email"} at 6:30 UTC daily.
        </p>
        <Button
          disabled={save.isPending || topics.length < 3}
          onClick={() =>
            save.mutate({
              name, industry, job_role: jobRole, seniority, topics,
              keywords: keywords.split(",").map((k) => k.trim()).filter(Boolean),
            })
          }
          className="transition-transform active:scale-[0.98]"
          data-testid="btn-save-settings"
        >
          {save.isPending ? "Saving…" : "Save interests"}
        </Button>
      </div>
    </div>
  );
}

export function Settings() {
  const { data: me } = useMe();
  if (!me) return null;
  return <SettingsForm me={me} />;
}

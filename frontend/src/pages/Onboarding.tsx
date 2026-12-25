import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ArrowRight, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { apiGet, apiPatch } from "@/lib/api";
import { useMe, useTaxonomy } from "@/lib/hooks";
import type { CrmSuggestion, Option, Profile, ProfileUpdate, Topic } from "@/lib/types";
import { cn } from "@/lib/utils";

export function TopicMesh({ topics, selected, onToggle }: { topics: Topic[]; selected: string[]; onToggle: (slug: string) => void }) {
  const groups = useMemo(() => {
    const m = new Map<string, Topic[]>();
    topics.forEach((t) => m.set(t.group, [...(m.get(t.group) ?? []), t]));
    return [...m.entries()];
  }, [topics]);
  return (
    <div className="space-y-6" data-testid="topic-mesh">
      {groups.map(([group, items]) => (
        <div key={group}>
          <p className="mb-2.5 font-mono text-[11px] uppercase tracking-[0.1em] text-muted-foreground">{group}</p>
          <div className="flex flex-wrap gap-2">
            {items.map((t) => {
              const on = selected.includes(t.slug);
              return (
                <button
                  key={t.slug}
                  type="button"
                  onClick={() => onToggle(t.slug)}
                  aria-pressed={on}
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-sm transition-[background-color,border-color,color,transform] duration-150 active:scale-[0.97]",
                    on ? "border-terracotta bg-terracotta text-white" : "border-border bg-white text-ink hover:border-ink",
                  )}
                  data-testid={`topic-chip-${t.slug}`}
                >
                  {on && <Check className="size-3.5" />}
                  {t.label}
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}

export function OptionSelect({ id, label, value, options, onChange }: { id: string; label: string; value: string; options: Option[]; onChange: (v: string) => void }) {
  const labels = Object.fromEntries(options.map((o) => [o.slug, o.label]));
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      <Select value={value} onValueChange={(v: string) => onChange(v)}>
        <SelectTrigger id={id} className="w-full bg-white" data-testid={`select-${id}`}>
          <SelectValue placeholder="Choose…">{(v) => labels[v as string] ?? "Choose…"}</SelectValue>
        </SelectTrigger>
        <SelectContent>
          {options.map((o) => (
            <SelectItem key={o.slug} value={o.slug} data-testid={`option-${id}-${o.slug}`}>
              {o.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}

function OnboardingForm({ me }: { me: Profile }) {
  const { data: tax } = useTaxonomy();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [industry, setIndustry] = useState(me.industry ?? "");
  const [jobRole, setJobRole] = useState(me.job_role ?? "");
  const [seniority, setSeniority] = useState(me.seniority ?? "");
  const [topics, setTopics] = useState<string[]>(me.topics ?? []);
  const [keywords, setKeywords] = useState((me.keywords ?? []).join(", "));
  const crm = useQuery({ queryKey: ["crm-suggestion"], queryFn: () => apiGet<CrmSuggestion>("/me/crm-suggestion"), staleTime: Infinity });
  const [prefilled, setPrefilled] = useState<string[]>([]);
  useEffect(() => {
    const c = crm.data;
    if (!c?.found) return;
    const filled: string[] = [];
    // Only fill what the reader hasn't chosen yet; they can change everything.
    if (c.industry) setIndustry((v) => (v ? v : (filled.push("industry"), c.industry ?? "")));
    if (c.job_role) setJobRole((v) => (v ? v : (filled.push("role"), c.job_role ?? "")));
    if (c.seniority) setSeniority((v) => (v ? v : (filled.push("seniority"), c.seniority ?? "")));
    if (c.topics.length) setTopics((t) => (t.length ? t : (filled.push("starter topics"), c.topics)));
    setPrefilled([...new Set(filled)]);
  }, [crm.data]);

  const save = useMutation({
    mutationFn: (body: ProfileUpdate) => apiPatch<Profile>("/me", body),
    onSuccess: (p) => {
      qc.setQueryData(["me"], p);
      void qc.invalidateQueries({ queryKey: ["today"] });
      toast.success("Profile saved — assembling your first briefing.");
      navigate("/today");
    },
    onError: () => toast.error("Couldn't save your profile. Check the fields and try again."),
  });

  const toggle = (slug: string) => setTopics((t) => (t.includes(slug) ? t.filter((x) => x !== slug) : [...t, slug]));
  const ready = industry && jobRole && seniority && topics.length >= 3;

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6 md:py-14">
      <p className="font-mono text-xs uppercase tracking-[0.12em] text-terracotta">Set up your edition</p>
      <h1 className="mt-3 font-heading text-4xl font-semibold tracking-tight">Tell us what you need to know.</h1>
      <p className="mt-3 max-w-xl text-muted-foreground">
        Your role and industry seed the first briefings; what you read teaches the engine the rest.
      </p>

      {crm.data?.found && (
        <div className="mt-8 flex items-start gap-3 rounded-md border border-terracotta/30 bg-terracotta/5 p-4 text-sm animate-in fade-in slide-in-from-top-1" data-testid="crm-prefill-banner">
          <Sparkles className="mt-0.5 size-4 shrink-0 text-terracotta" />
          <p>
            We filled this in from your company's CRM record
            {crm.data.jobtitle ? <> (<span className="font-medium">{crm.data.jobtitle}</span>{crm.data.company ? ` at ${crm.data.company}` : ""})</> : crm.data.company ? ` at ${crm.data.company}` : ""}.
            {" "}Change anything that's off, then build your briefing.
          </p>
        </div>
      )}
      <section className="mt-10 grid gap-5 rounded-md border border-border bg-white p-6 sm:grid-cols-3" data-prefilled={prefilled.join(",")}>
        <OptionSelect id="industry" label="Your company's industry" value={industry} options={tax?.industries ?? []} onChange={setIndustry} />
        <OptionSelect id="job-role" label="Your role" value={jobRole} options={tax?.job_roles ?? []} onChange={setJobRole} />
        <OptionSelect id="seniority" label="Seniority" value={seniority} options={tax?.seniority ?? []} onChange={setSeniority} />
      </section>

      <section className="mt-8">
        <div className="mb-4 flex items-baseline justify-between">
          <h2 className="font-heading text-2xl font-semibold">Topics you follow</h2>
          <span className="font-mono text-xs text-muted-foreground" data-testid="topic-count">
            Picked {topics.length} of {tax?.topics.length ?? 40} · min 3
          </span>
        </div>
        <TopicMesh topics={tax?.topics ?? []} selected={topics} onToggle={toggle} />
      </section>

      <section className="mt-8 max-w-xl space-y-1.5">
        <Label htmlFor="keywords">Companies or keywords to watch (optional)</Label>
        <Input id="keywords" value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="e.g. nvidia, stripe, tariffs" className="bg-white" data-testid="input-keywords" />
      </section>

      <div className="sticky bottom-0 mt-10 flex items-center justify-between gap-4 border-t border-border bg-paper/90 py-4 backdrop-blur">
        <p className="text-sm text-muted-foreground">{ready ? "Ready when you are." : "Pick industry, role, seniority and at least 3 topics."}</p>
        <Button
          disabled={!ready || save.isPending}
          onClick={() =>
            save.mutate({
              industry, job_role: jobRole, seniority, topics,
              keywords: keywords.split(",").map((k) => k.trim()).filter(Boolean),
              onboarding_complete: true,
            })
          }
          className="gap-2 transition-transform active:scale-[0.98]"
          data-testid="btn-complete-onboarding"
        >
          {save.isPending ? "Saving…" : "Build my briefing"} <ArrowRight className="size-4" />
        </Button>
      </div>
    </div>
  );
}

export default function Onboarding() {
  const { data: me } = useMe();
  if (!me) return null;
  return <OnboardingForm me={me} />;
}

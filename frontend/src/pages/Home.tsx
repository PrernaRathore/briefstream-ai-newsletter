import { Link, Navigate } from "react-router-dom";
import { Show } from "@clerk/react";
import { ArrowRight, Layers, Filter, Sparkles, Send } from "lucide-react";
import { buttonVariants } from "@/components/ui/button";
import { useMe } from "@/lib/hooks";

function SignedInRedirect() {
  const { data: me } = useMe();
  if (!me) return <div className="min-h-svh bg-paper" data-testid="home-redirecting" />;
  return <Navigate to={me.onboarding_complete ? "/today" : "/onboarding"} replace />;
}

const STAGES = [
  { icon: Layers, k: "01", t: "Ingest", d: "RSS feeds and wire services pulled every two hours, normalised and AI-tagged into 40 topics." },
  { icon: Filter, k: "02", t: "Dedupe", d: "Five outlets, one story. Semantic similarity plus an AI judge keeps only the best version." },
  { icon: Sparkles, k: "03", t: "Score & summarise", d: "Recency, real business importance and source quality — then a clean three-sentence summary." },
  { icon: Send, k: "04", t: "Personalise & deliver", d: "Eight stories chosen for your role, industry and reading history, in your inbox at 6:30." },
];

const SAMPLE = [
  { u: "breaking", t: "CFPB caps credit-card late fees at $8, banks prepare compliance overhauls", why: "Directly hits card-issuer revenue models your finance team forecasts." },
  { u: "significant", t: "Synopsys clears final regulatory hurdle for $35B Ansys acquisition", why: "Signals the M&A window is open for design-software consolidation." },
  { u: "significant", t: "Solar plus storage wins 71% of new US capacity additions", why: "Reshapes energy procurement assumptions for your operations budget." },
];

function Landing() {
  return (
    <div className="min-h-svh bg-paper">
      <header className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <span className="font-heading text-xl font-semibold tracking-tight">BriefStream</span>
        <div className="flex items-center gap-2">
          <Link to="/sign-in" className={buttonVariants({ variant: "ghost", size: "sm" })} data-testid="landing-sign-in">
            Sign in
          </Link>
          <Link to="/sign-up" className={buttonVariants({ size: "sm" })} data-testid="landing-get-started">
            Get your briefing
          </Link>
        </div>
      </header>

      <section className="mx-auto grid max-w-7xl gap-12 px-4 pt-10 pb-20 sm:px-6 lg:grid-cols-[1.15fr_1fr] lg:pt-20">
        <div className="animate-rise">
          <p className="font-mono text-xs uppercase tracking-[0.12em] text-terracotta">The morning briefing, rebuilt by AI</p>
          <h1 className="mt-5 font-heading text-[40px] leading-[1.05] font-semibold tracking-tight text-ink sm:text-[56px]">
            Thousands of articles read.
            <br />
            <span className="italic text-terracotta">Eight</span> that matter to you.
          </h1>
          <p className="mt-6 max-w-xl text-lg leading-relaxed text-muted-foreground">
            BriefStream ingests news from dozens of sources, removes duplicates, scores every story for genuine significance,
            and assembles a briefing unique to your role and industry — every morning, with no editorial team.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/sign-up" className={buttonVariants({ size: "lg" }) + " gap-2"} data-testid="hero-cta">
              Build my briefing <ArrowRight className="size-4" />
            </Link>
            <Link to="/sign-in" className={buttonVariants({ variant: "outline", size: "lg" })} data-testid="hero-sign-in">
              I already subscribe
            </Link>
          </div>
          <dl className="mt-12 grid max-w-lg grid-cols-3 gap-6 border-t border-border pt-6">
            {[["40", "topics tracked"], ["2h", "ingest cycle"], ["8", "stories / day"]].map(([n, l]) => (
              <div key={l}>
                <dt className="font-heading text-3xl font-semibold text-ink">{n}</dt>
                <dd className="mt-1 text-xs text-muted-foreground">{l}</dd>
              </div>
            ))}
          </dl>
        </div>

        <div className="relative animate-rise [animation-delay:120ms]">
          <div className="absolute -top-4 -left-4 hidden h-full w-full rounded-md border border-border bg-bone lg:block" />
          <div className="relative rounded-md border border-border bg-white p-6 shadow-[0_24px_60px_-30px_rgba(20,22,24,0.35)] sm:p-8" data-testid="sample-briefing">
            <div className="border-b-2 border-terracotta pb-4">
              <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-terracotta">Sample edition · CFO, Manufacturing</p>
              <p className="mt-1 font-heading text-2xl font-semibold">Your Tuesday briefing</p>
            </div>
            {SAMPLE.map((s, i) => (
              <div key={s.t} className="border-b border-border py-4 last:border-0">
                <span className="font-mono text-[10px] uppercase tracking-[0.08em] text-muted-foreground">
                  0{i + 1} · {s.u}
                </span>
                <p className="mt-1 font-heading text-[17px] leading-snug font-semibold">{s.t}</p>
                <p className="mt-2 border-l-2 border-terracotta bg-[#F4F1EA] px-3 py-2 text-xs italic text-[#1E2226]">{s.why}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="border-t border-border bg-bone/60">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6">
          <h2 className="max-w-xl font-heading text-3xl font-semibold tracking-tight">AI at every stage — not an afterthought.</h2>
          <div className="mt-10 grid gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-2 lg:grid-cols-4">
            {STAGES.map(({ icon: Icon, k, t, d }) => (
              <div key={k} className="bg-paper p-6 transition-colors duration-200 hover:bg-white" data-testid={`landing-stage-${k}`}>
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs text-terracotta">{k}</span>
                  <Icon className="size-5 text-ink" />
                </div>
                <p className="mt-6 font-heading text-lg font-semibold">{t}</p>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
      <footer className="mx-auto max-w-7xl px-4 py-8 text-xs text-muted-foreground sm:px-6">BriefStream · personalised intelligence briefings</footer>
    </div>
  );
}

export default function Home() {
  return (
    <>
      <Show when="signed-in">
        <SignedInRedirect />
      </Show>
      <Show when="signed-out">
        <Landing />
      </Show>
    </>
  );
}

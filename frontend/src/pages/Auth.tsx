import { SignIn, SignUp } from "@clerk/react";

function AuthLayout({ children, mode }: { children: React.ReactNode; mode: "in" | "up" }) {
  return (
    <div className="grid min-h-svh bg-paper lg:grid-cols-2">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-ink p-12 text-paper lg:flex">
        <span className="font-heading text-2xl font-semibold">BriefStream</span>
        <blockquote className="max-w-md">
          <p className="font-heading text-3xl leading-snug italic">
            “I used to scroll for forty minutes and still miss what mattered. Now it's eight stories, with coffee.”
          </p>
          <footer className="mt-5 font-mono text-xs uppercase tracking-[0.12em] text-[#A1A8B2]">VP Strategy · Fintech</footer>
        </blockquote>
        <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-[#A1A8B2]">Ingest · Dedupe · Score · Personalise · Deliver</p>
      </aside>
      <div className="flex items-center justify-center px-4 py-10" data-testid={mode === "in" ? "sign-in-page" : "sign-up-page"}>
        {children}
      </div>
    </div>
  );
}

export function SignInPage() {
  return (
    <AuthLayout mode="in">
      <SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" withSignUp />
    </AuthLayout>
  );
}

export function SignUpPage() {
  return (
    <AuthLayout mode="up">
      <SignUp routing="path" path="/sign-up" signInUrl="/sign-in" />
    </AuthLayout>
  );
}

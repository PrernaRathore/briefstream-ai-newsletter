import { Navigate } from "react-router-dom";
import { Show } from "@clerk/react";
import AppShell from "@/components/AppShell";
import { useMe } from "@/lib/hooks";

function Gate({ children, admin, allowUnonboarded }: { children: React.ReactNode; admin?: boolean; allowUnonboarded?: boolean }) {
  const { data: me, isError } = useMe();
  if (isError) {
    return (
      <AppShell>
        <p className="mx-auto max-w-3xl px-6 py-16 text-muted-foreground" data-testid="profile-error">
          We couldn't load your profile right now. Refresh to try again.
        </p>
      </AppShell>
    );
  }
  if (!me) return <AppShell><div className="h-[60vh]" data-testid="profile-loading" /></AppShell>;
  if (!allowUnonboarded && !me.onboarding_complete) return <Navigate to="/onboarding" replace />;
  if (admin && me.role !== "admin") return <Navigate to="/today" replace />;
  return <AppShell>{children}</AppShell>;
}

export default function Protected(props: { children: React.ReactNode; admin?: boolean; allowUnonboarded?: boolean }) {
  return (
    <>
      <Show when="signed-in">
        <Gate {...props} />
      </Show>
      <Show when="signed-out">
        <Navigate to="/sign-in" replace />
      </Show>
    </>
  );
}

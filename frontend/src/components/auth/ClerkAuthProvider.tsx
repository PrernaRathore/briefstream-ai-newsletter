import { useEffect, useLayoutEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ClerkProvider, useAuth } from "@clerk/react";
import { beginSession, configureAuthSession } from "@/lib/session";

// Brand Clerk once: styles sign-in, sign-up and the user menu.
const appearance = {
  variables: {
    colorPrimary: "#141618",
    colorPrimaryForeground: "#FAFAF7",
    colorBackground: "#FFFFFF",
    colorForeground: "#141618",
    colorInput: "#FFFFFF",
    colorInputForeground: "#141618",
    colorBorder: "#E5E2D8",
    fontFamily: "'Plus Jakarta Sans Variable', sans-serif",
    borderRadius: "0.375rem",
  },
};

interface ClerkConfig {
  enabled: boolean;
  publishable_key: string;
  proxy_url: string;
}

// Registers getToken for lib/api and clears the query cache whenever the session switches.
function AuthBridge({ children }: { children: React.ReactNode }) {
  const { isLoaded, sessionId, getToken, signOut } = useAuth();
  const [readySession, setReadySession] = useState<typeof sessionId>();
  useLayoutEffect(() => {
    if (!isLoaded) return;
    configureAuthSession({ getToken: () => getToken(), signOut: (redirectUrl) => signOut({ redirectUrl }) });
    if (readySession === sessionId) return;
    if (readySession !== undefined) beginSession();
    setReadySession(sessionId);
  }, [isLoaded, sessionId, readySession, getToken, signOut]);
  return isLoaded && sessionId !== undefined && readySession === sessionId ? children : null;
}

function Splash({ text }: { text: string }) {
  return (
    <div className="flex min-h-svh items-center justify-center bg-paper" data-testid="auth-loading">
      <p className="font-mono text-xs uppercase tracking-[0.12em] text-muted-foreground">{text}</p>
    </div>
  );
}

// Starts Clerk from the backend's runtime config, so deploy's live keys need no rebuild.
export default function ClerkAuthProvider({ children }: { children: React.ReactNode }) {
  const navigate = useNavigate();
  const [config, setConfig] = useState<ClerkConfig | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async (attempt = 0): Promise<void> => {
      try {
        const cfg = (await (await fetch("/api/clerk/config")).json()) as ClerkConfig;
        if (cfg.enabled) {
          if (!cancelled) setConfig(cfg);
          return;
        }
      } catch {
        /* backend restarting; retry */
      }
      if (cancelled) return;
      if (attempt >= 20) {
        setUnavailable(true);
        return;
      }
      setTimeout(() => void load(attempt + 1), 1500);
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  if (unavailable) return <Splash text="Sign-in is unavailable right now. Refresh the page to try again." />;
  if (!config) return <Splash text="BriefStream · loading edition" />;
  return (
    <ClerkProvider
      publishableKey={config.publishable_key}
      proxyUrl={config.proxy_url || undefined}
      appearance={appearance}
      routerPush={(to: string) => navigate(to)}
      routerReplace={(to: string) => navigate(to, { replace: true })}
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
      signInFallbackRedirectUrl="/"
      signUpFallbackRedirectUrl="/"
      afterSignOutUrl="/"
    >
      <AuthBridge>{children}</AuthBridge>
    </ClerkProvider>
  );
}

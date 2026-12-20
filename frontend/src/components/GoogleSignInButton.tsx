import { useEffect, useRef, useState } from "react";

interface GoogleCredentialResponse {
  credential?: string;
}

interface GoogleAccountsId {
  initialize: (config: {
    client_id: string;
    callback: (response: GoogleCredentialResponse) => void;
    cancel_on_tap_outside?: boolean;
  }) => void;
  renderButton: (
    parent: HTMLElement,
    options: {
      theme?: "outline" | "filled_blue" | "filled_black";
      size?: "large" | "medium" | "small";
      text?: "signin_with" | "signup_with" | "continue_with" | "signin";
      shape?: "rectangular" | "pill" | "circle" | "square";
      width?: number;
    }
  ) => void;
}

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: GoogleAccountsId;
      };
    };
  }
}

interface GoogleSignInButtonProps {
  disabled?: boolean;
  onCredential: (credential: string) => void;
  onError: (message: string) => void;
  onCancel?: () => void;
}

const GSI_SCRIPT_SRC = "https://accounts.google.com/gsi/client";

function loadGsiScript(): Promise<void> {
  if (window.google?.accounts?.id) {
    return Promise.resolve();
  }
  const existing = document.querySelector<HTMLScriptElement>(`script[src="${GSI_SCRIPT_SRC}"]`);
  if (existing) {
    return new Promise((resolve, reject) => {
      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener("error", () => reject(new Error("Failed to load Google Sign-In.")), { once: true });
    });
  }
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = GSI_SCRIPT_SRC;
    script.async = true;
    script.defer = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error("Failed to load Google Sign-In."));
    document.head.appendChild(script);
  });
}

export function GoogleSignInButton({
  disabled = false,
  onCredential,
  onError,
  onCancel,
}: GoogleSignInButtonProps) {
  const clientId = (import.meta.env.VITE_GOOGLE_CLIENT_ID || "")
    .trim()
    .replace(/^['"]|['"]$/g, "");
  const containerRef = useRef<HTMLDivElement | null>(null);
  const callbacksRef = useRef({ onCredential, onError, onCancel });
  callbacksRef.current = { onCredential, onError, onCancel };
  const [loading, setLoading] = useState(Boolean(clientId));
  const [scriptError, setScriptError] = useState<string | null>(null);

  useEffect(() => {
    if (!clientId) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setScriptError(null);

    loadGsiScript()
      .then(() => {
        if (!active || !containerRef.current) return;
        const gsi = window.google?.accounts?.id;
        if (!gsi) {
          throw new Error("Google Identity Services unavailable.");
        }
        containerRef.current.innerHTML = "";
        const availableWidth = containerRef.current.clientWidth || 320;
        const buttonWidth = Math.max(220, Math.min(360, availableWidth));
        gsi.initialize({
          client_id: clientId,
          callback: (response) => {
            if (!response.credential) {
              callbacksRef.current.onCancel?.();
              return;
            }
            callbacksRef.current.onCredential(response.credential);
          },
          cancel_on_tap_outside: true,
        });
        gsi.renderButton(containerRef.current, {
          theme: "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          width: buttonWidth,
        });
      })
      .catch(() => {
        if (!active) return;
        const msg = "Unable to load Google Sign-In. You can still sign in with username and password.";
        setScriptError(msg);
        callbacksRef.current.onError(msg);
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [clientId]);

  if (!clientId) {
    return (
      <div className="rounded-md border border-subtle bg-elevated px-3 py-2 text-xs text-muted">
        Google Sign-In is not configured in this environment (`VITE_GOOGLE_CLIENT_ID` unset).
      </div>
    );
  }

  return (
    <div className={`space-y-2 ${disabled ? "pointer-events-none opacity-60" : ""}`}>
      {loading && (
        <div className="h-10 w-full animate-pulse rounded-md border border-subtle bg-elevated" />
      )}
      <div
        ref={containerRef}
        className="flex min-h-[40px] items-center justify-center"
        aria-label="Sign in with Google"
      />
      {scriptError && (
        <p className="text-xs text-muted">{scriptError}</p>
      )}
    </div>
  );
}

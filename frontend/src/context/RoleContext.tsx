import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { apiClient, fetchCurrentAccount, googleSignIn } from "../api/client";
import type { AccountProfile, ViewerRole, WorkspaceView } from "../types/api";

const SESSION_STORAGE_KEY = "artha_auth_session_v1";

interface StoredSession {
  token: string;
  expiresAt: number | null;
}

function readStoredSession(): StoredSession | null {
  try {
    const raw = window.localStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredSession>;
    if (!parsed || typeof parsed.token !== "string" || !parsed.token.trim()) {
      window.localStorage.removeItem(SESSION_STORAGE_KEY);
      return null;
    }
    const expiresAt = typeof parsed.expiresAt === "number" ? parsed.expiresAt : null;
    if (expiresAt !== null && expiresAt * 1000 <= Date.now()) {
      window.localStorage.removeItem(SESSION_STORAGE_KEY);
      return null;
    }
    return { token: parsed.token, expiresAt };
  } catch {
    return null;
  }
}

function writeStoredSession(token: string, expiresAt: number | null) {
  try {
    window.localStorage.setItem(
      SESSION_STORAGE_KEY,
      JSON.stringify({ token, expiresAt })
    );
  } catch {
    // Ignore storage quota/private mode errors; session stays active in memory.
  }
}

function clearStoredSession() {
  try {
    window.localStorage.removeItem(SESSION_STORAGE_KEY);
  } catch {
    // Ignore storage access errors.
  }
}

interface Identity {
  role: ViewerRole;
  account: AccountProfile | null;
  restoring: boolean;
  workspaceView: WorkspaceView;
  setWorkspaceView: (view: WorkspaceView) => void;
  authenticate: (mode: "login" | "register", username: string, password: string) => Promise<AccountProfile>;
  authenticateGoogle: (credential: string) => Promise<AccountProfile>;
  refreshAccount: () => Promise<AccountProfile | null>;
  logout: () => void;
}

const RoleContext = createContext<Identity>({
  role: "buyer",
  account: null,
  restoring: false,
  workspaceView: "buyer",
  setWorkspaceView: () => {},
  authenticate: async () => ({ username: "", role: "buyer" }),
  authenticateGoogle: async () => ({ username: "", role: "buyer" }),
  refreshAccount: async () => null,
  logout: () => {},
});

export function RoleProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<AccountProfile | null>(null);
  const [restoring, setRestoring] = useState<boolean>(() => {
    const saved = readStoredSession();
    if (saved) {
      apiClient.defaults.headers.common.Authorization = `Bearer ${saved.token}`;
      return true;
    }
    return false;
  });
  const [workspaceView, setWorkspaceViewState] = useState<WorkspaceView>("buyer");

  function clear() {
    delete apiClient.defaults.headers.common.Authorization;
    clearStoredSession();
    setAccount(null);
    setWorkspaceViewState("buyer");
  }

  function applySession(data: AccountProfile & { token?: string }) {
    if (data.token) {
      apiClient.defaults.headers.common.Authorization = `Bearer ${data.token}`;
      writeStoredSession(data.token, data.session_expires_at ?? null);
    }
    const profile: AccountProfile = {
      id: data.id,
      username: data.username,
      role: data.role,
      auth_provider: data.auth_provider,
      email: data.email ?? null,
      email_verified: Boolean(data.email_verified),
      display_name: data.display_name ?? null,
      session_expires_at: data.session_expires_at ?? null,
    };
    setAccount(profile);
    // Default developers to developer workspace; everyone else stays strictly in buyer view.
    setWorkspaceViewState(profile.role === "developer" ? "developer" : "buyer");
    setRestoring(false);
    return profile;
  }

  useEffect(() => {
    let active = true;
    if (restoring) {
      fetchCurrentAccount()
        .then((data) => {
          if (!active) return;
          applySession(data);
        })
        .catch(() => {
          if (!active) return;
          clear();
          setRestoring(false);
        });
    }
    return () => {
      active = false;
    };
    // Run once on mount to verify any persisted token against GET /api/auth/me.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const id = apiClient.interceptors.response.use(undefined, (error) => {
      const token = error.config?.headers?.Authorization;
      if (
        error.response?.status === 401 &&
        token &&
        token === apiClient.defaults.headers.common.Authorization
      ) {
        clear();
      }
      return Promise.reject(error);
    });

    function onStorage(event: StorageEvent) {
      if (event.key !== SESSION_STORAGE_KEY) return;
      if (!event.newValue) {
        delete apiClient.defaults.headers.common.Authorization;
        setAccount(null);
        setWorkspaceViewState("buyer");
      } else {
        const next = readStoredSession();
        if (next) {
          apiClient.defaults.headers.common.Authorization = `Bearer ${next.token}`;
          void refreshAccount();
        }
      }
    }

    window.addEventListener("storage", onStorage);
    return () => {
      apiClient.interceptors.response.eject(id);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  async function authenticate(
    mode: "login" | "register",
    username: string,
    password: string
  ): Promise<AccountProfile> {
    const { data } = await apiClient.post<AccountProfile & { token: string }>(
      `/auth/${mode}`,
      { username, password }
    );
    return applySession(data);
  }

  async function authenticateGoogle(credential: string): Promise<AccountProfile> {
    const data = await googleSignIn(credential);
    return applySession(data);
  }

  async function refreshAccount(): Promise<AccountProfile | null> {
    if (!apiClient.defaults.headers.common.Authorization) {
      clear();
      return null;
    }
    try {
      const data = await fetchCurrentAccount();
      setAccount(data);
      if (data.role !== "developer") {
        setWorkspaceViewState("buyer");
      }
      return data;
    } catch {
      clear();
      return null;
    }
  }

  function setWorkspaceView(view: WorkspaceView) {
    // UI-only preview toggle for verified developers; never alters backend permissions.
    if (account?.role !== "developer") {
      setWorkspaceViewState("buyer");
      return;
    }
    setWorkspaceViewState(view);
  }

  function logout() {
    void apiClient.post("/auth/logout").catch(() => {
      window.alert("Signed out here. The server could not confirm revocation.");
    });
    clear();
  }

  const effectiveRole: ViewerRole = account?.role ?? "buyer";
  const effectiveWorkspace: WorkspaceView =
    effectiveRole === "developer" ? workspaceView : "buyer";

  return (
    <RoleContext.Provider
      key={account?.username ?? ""}
      value={{
        role: effectiveRole,
        account,
        restoring,
        workspaceView: effectiveWorkspace,
        setWorkspaceView,
        authenticate,
        authenticateGoogle,
        refreshAccount,
        logout,
      }}
    >
      {children}
    </RoleContext.Provider>
  );
}

export function useViewerRole() {
  return useContext(RoleContext);
}

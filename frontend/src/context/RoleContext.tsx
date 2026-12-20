import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { apiClient } from "../api/client";
import type { ViewerRole } from "../types/api";

interface Account { username: string; role: ViewerRole }
interface Identity {
  role: ViewerRole;
  account: Account | null;
  authenticate: (mode: "login" | "register", username: string, password: string) => Promise<void>;
  logout: () => void;
}

const RoleContext = createContext<Identity>({
  role: "buyer", account: null, authenticate: async () => {}, logout: () => {},
});

export function RoleProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null>(null);

  function clear() {
    delete apiClient.defaults.headers.common.Authorization;
    setAccount(null);
  }

  useEffect(() => {
    const id = apiClient.interceptors.response.use(undefined, error => {
      const token = error.config?.headers?.Authorization;
      if (error.response?.status === 401 && token && token === apiClient.defaults.headers.common.Authorization) clear();
      return Promise.reject(error);
    });
    return () => apiClient.interceptors.response.eject(id);
  }, []);

  async function authenticate(mode: "login" | "register", username: string, password: string) {
    const { data } = await apiClient.post<Account & {token: string}>(`/auth/${mode}`, {username, password});
    apiClient.defaults.headers.common.Authorization = `Bearer ${data.token}`;
    setAccount({ username: data.username, role: data.role });
  }

  function logout() {
    void apiClient.post("/auth/logout").catch(() => {
      window.alert("Signed out here. The server could not confirm revocation.");
    });
    clear();
  }

  return (
    <RoleContext.Provider key={account?.username ?? ""} value={{ role: account?.role ?? "buyer", account, authenticate, logout }}>
      {children}
    </RoleContext.Provider>
  );
}

export function useViewerRole() {
  return useContext(RoleContext);
}

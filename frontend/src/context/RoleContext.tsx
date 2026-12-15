import { createContext, useContext, useState, type ReactNode } from "react";
import type { ViewerRole } from "../types/api";

interface RoleContextValue {
  role: ViewerRole;
  setRole: (role: ViewerRole) => void;
}

const RoleContext = createContext<RoleContextValue>({
  role: "buyer",
  setRole: () => {},
});

export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRole] = useState<ViewerRole>("buyer");
  return <RoleContext.Provider value={{ role, setRole }}>{children}</RoleContext.Provider>;
}

export function useViewerRole(): RoleContextValue {
  return useContext(RoleContext);
}

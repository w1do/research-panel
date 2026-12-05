import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { useCurrentUser } from "@/api/hooks/use-auth";
import { ApiError } from "@/api/client";
import { clearToken, getToken, setToken, UNAUTHORIZED_EVENT } from "@/lib/auth-storage";

import { AuthContext, type AuthContextValue } from "./auth-context";

export function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setTokenState] = useState<string | null>(() => getToken());
  const queryClient = useQueryClient();
  const userQuery = useCurrentUser(token !== null);

  useEffect(() => {
    const handleUnauthorized = () => {
      setTokenState(null);
      queryClient.clear();
    };
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, [queryClient]);

  useEffect(() => {
    if (userQuery.error instanceof ApiError && userQuery.error.status === 401) {
      clearToken();
      setTokenState(null);
    }
  }, [userQuery.error]);

  const signIn = useCallback(
    (nextToken: string) => {
      setToken(nextToken);
      setTokenState(nextToken);
      void queryClient.invalidateQueries();
    },
    [queryClient],
  );

  const signOut = useCallback(() => {
    clearToken();
    setTokenState(null);
    queryClient.clear();
  }, [queryClient]);

  const email = userQuery.data?.email ?? null;

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      email,
      isAuthenticated: token !== null,
      signIn,
      signOut,
    }),
    [token, email, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

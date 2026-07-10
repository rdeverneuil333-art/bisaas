"use client";

import { create } from "zustand";
import { persist } from "zustand/middleware";
import { apiClient } from "@/services/apiClient";
import { clearAccessTokenCookie, setAccessTokenCookie } from "@/lib/authCookies";

export type AuthUser = {
  user_id: string;
  tenant_id: string;
  email: string;
  full_name?: string;
  role: string;
  is_active: boolean;
};

type AuthState = {
  user: AuthUser | null;
  accessToken: string | null;
  refreshToken: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<string | null>;
  setTokens: (access: string, refresh: string, user: AuthUser) => void;
};

function syncAccessCookie(access: string | null) {
  if (access) setAccessTokenCookie(access);
  else clearAccessTokenCookie();
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      setTokens: (access, refresh, user) => {
        syncAccessCookie(access);
        set({ accessToken: access, refreshToken: refresh, user });
      },
      login: async (email, password) => {
        const { data } = await apiClient.post("/auth/login", { email, password });
        syncAccessCookie(data.access_token);
        set({
          accessToken: data.access_token,
          refreshToken: data.refresh_token,
          user: data.user,
        });
      },
      logout: async () => {
        const refresh = get().refreshToken;
        try {
          if (refresh) await apiClient.post("/auth/logout", { refresh_token: refresh });
        } catch {
          /* ignore */
        }
        clearAccessTokenCookie();
        set({ user: null, accessToken: null, refreshToken: null });
      },
      refresh: async () => {
        const refreshToken = get().refreshToken;
        if (!refreshToken) return null;
        const { data } = await apiClient.post("/auth/refresh", { refresh_token: refreshToken });
        syncAccessCookie(data.access_token);
        set({
          accessToken: data.access_token,
          refreshToken: data.refresh_token,
          user: data.user ?? get().user,
        });
        return data.access_token as string;
      },
    }),
    {
      name: "ccaas-auth",
      onRehydrateStorage: () => (state) => {
        if (state?.accessToken) syncAccessCookie(state.accessToken);
      },
    }
  )
);

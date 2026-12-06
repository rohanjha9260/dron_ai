"use client";

import { create } from "zustand";
import { getQueryClient } from "@/components/Providers";
import { api, ApiError, type AuthUser } from "@/lib/api";

interface AuthState {
  user: AuthUser | null;
  loading: boolean;
  error: string | null;
  sessionGen: number;
  setUser: (user: AuthUser | null) => void;
  refreshSession: () => Promise<AuthUser | null>;
  logout: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  loading: false,
  error: null,
  sessionGen: 0,
  setUser: (user) => {
    const prevId = get().user?.id ?? null;
    const nextId = user?.id ?? null;
    if (prevId !== nextId) {
      getQueryClient().clear();
    }
    set((s) => ({ user, error: null, sessionGen: s.sessionGen + 1 }));
  },
  refreshSession: async () => {
    const gen = get().sessionGen;
    set({ loading: true, error: null });
    try {
      const res = await api.me();
      if (get().sessionGen !== gen) {
        return get().user;
      }
      const prevId = get().user?.id ?? null;
      if (prevId && prevId !== res.user.id) {
        getQueryClient().clear();
      }
      set({ user: res.user, loading: false, error: null });
      return res.user;
    } catch (err) {
      if (get().sessionGen !== gen) {
        return get().user;
      }
      const message =
        err instanceof ApiError && err.status === 401
          ? null
          : err instanceof Error
            ? err.message
            : "Failed to verify session";
      set({ user: null, loading: false, error: message });
      return null;
    }
  },
  logout: async () => {
    set((s) => ({ sessionGen: s.sessionGen + 1 }));
    try {
      await api.logout();
    } finally {
      getQueryClient().clear();
      set({ user: null, error: null });
    }
  },
}));

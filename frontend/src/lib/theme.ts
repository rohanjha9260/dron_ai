"use client";

import { useCallback, useEffect, useState } from "react";

const STORAGE_KEY = "dron_theme";
const THEME_EVENT = "dron-theme-change";

let memoryTheme: boolean | null = null;

export function applyTheme(isDark: boolean): void {
  if (typeof document !== "undefined") {
    document.documentElement.classList.toggle("dark", isDark);
  }
}

export function getStoredTheme(): boolean {
  if (memoryTheme !== null) return memoryTheme;
  if (typeof window === "undefined") return false;
  try {
    return localStorage.getItem(STORAGE_KEY) === "dark";
  } catch {
    return false;
  }
}

export function useTheme() {
  const [dark, setDark] = useState(false);

  useEffect(() => {
    const sync = () => {
      const next = getStoredTheme();
      setDark(next);
      applyTheme(next);
    };
    const onStorage = () => {
      memoryTheme = null;
      sync();
    };
    sync();
    window.addEventListener(THEME_EVENT, sync);
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener(THEME_EVENT, sync);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const toggleTheme = useCallback(() => {
    const next = !getStoredTheme();
    memoryTheme = next;
    try {
      localStorage.setItem(STORAGE_KEY, next ? "dark" : "light");
    } catch {
      // keep in-memory theme when storage is unavailable
    }
    applyTheme(next);
    setDark(next);
    window.dispatchEvent(new Event(THEME_EVENT));
  }, []);

  return { dark, toggleTheme };
}

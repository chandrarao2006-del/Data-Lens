"use client";

import { create } from "zustand";
import { createSession, getCurrentSession, type SessionInfo } from "@/lib/api";

const SESSION_STORAGE_KEY = "datalens_session_id";
const ACTIVE_TABLE_KEY = "datalens_active_table_id";

interface SessionState {
  sessionId: string | null;
  activeTableId: string | null;
  sessionMeta: SessionInfo | null;
  isInitializing: boolean;
  sessionError: string | null;
  sidebarCollapsed: boolean;
  commandPaletteOpen: boolean;
  ensureSession: () => Promise<string | null>;
  resetSession: () => Promise<string | null>;
  setActiveTableId: (tableId: string | null) => void;
  toggleSidebar: () => void;
  setCommandPaletteOpen: (open: boolean) => void;
}

function readStoredValue(key: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(key);
  } catch {
    return null;
  }
}

function writeStoredValue(key: string, value: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (value) {
      window.sessionStorage.setItem(key, value);
    } else {
      window.sessionStorage.removeItem(key);
    }
  } catch {
    // Ignore sessionStorage access errors in restricted contexts
  }
}

export const useSessionStore = create<SessionState>((set, get) => ({
  sessionId: null,
  activeTableId: null,
  sessionMeta: null,
  isInitializing: false,
  sessionError: null,
  sidebarCollapsed: false,
  commandPaletteOpen: false,

  ensureSession: async () => {
    const existing = get().sessionId ?? readStoredValue(SESSION_STORAGE_KEY);
    const storedTableId = get().activeTableId ?? readStoredValue(ACTIVE_TABLE_KEY);
    if (get().isInitializing) return existing;

    set({ isInitializing: true, sessionError: null });
    try {
      if (existing) {
        try {
          const verified = await getCurrentSession(existing);
          writeStoredValue(SESSION_STORAGE_KEY, verified.session_id);
          set({
            sessionId: verified.session_id,
            activeTableId: storedTableId,
            sessionMeta: verified,
            isInitializing: false,
          });
          return verified.session_id;
        } catch {
          // Cookie missing/expired -> issue a fresh session
          writeStoredValue(ACTIVE_TABLE_KEY, null);
        }
      }

      const created = await createSession();
      writeStoredValue(SESSION_STORAGE_KEY, created.session_id);
      writeStoredValue(ACTIVE_TABLE_KEY, null);
      set({
        sessionId: created.session_id,
        activeTableId: null,
        sessionMeta: created,
        isInitializing: false,
      });
      return created.session_id;
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Unable to connect to Data Lens API";
      set({ isInitializing: false, sessionError: message });
      return null;
    }
  },

  resetSession: async () => {
    writeStoredValue(SESSION_STORAGE_KEY, null);
    writeStoredValue(ACTIVE_TABLE_KEY, null);
    set({ sessionId: null, activeTableId: null, sessionMeta: null });
    return get().ensureSession();
  },

  setActiveTableId: (tableId: string | null) => {
    writeStoredValue(ACTIVE_TABLE_KEY, tableId);
    set({ activeTableId: tableId });
  },

  toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),

  setCommandPaletteOpen: (open: boolean) => set({ commandPaletteOpen: open }),
}));

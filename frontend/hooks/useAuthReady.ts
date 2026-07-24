"use client";

import { useEffect, useState } from "react";
import { useAuthStore } from "@/stores/authStore";

/** Wait for persisted auth state before routing guards run. */
export function useAuthReady(): boolean {
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const persist = useAuthStore.persist;
    if (!persist) {
      setReady(true);
      return;
    }
    if (persist.hasHydrated()) {
      setReady(true);
      return;
    }
    return persist.onFinishHydration(() => setReady(true));
  }, []);

  return ready;
}

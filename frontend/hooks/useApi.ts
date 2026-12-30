"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";

export function useApi<T>(path: string | null, opts: { poll?: (d: T) => boolean; interval?: number } = {}) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const optsRef = useRef(opts);
  optsRef.current = opts;

  const load = useCallback(async (silent = false) => {
    if (!path) return;
    if (!silent) setLoading(true);
    try {
      setData(await api<T>(path));
      setError(null);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [path]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    if (!data || !optsRef.current.poll?.(data)) return;
    const t = setTimeout(() => load(true), optsRef.current.interval ?? 4000);
    return () => clearTimeout(t);
  }, [data, load]);

  return { data, error, loading, reload: () => load(), setData };
}

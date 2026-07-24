"use client";

import { startTransition, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

export type SlicerValues = Record<string, string[]>;

type UsePageSlicersOptions = {
  /** Initial values when a key is absent from the URL. */
  defaults?: Record<string, string[]>;
  /** Keys included in toApiParams(); defaults to all keys when omitted. */
  apiKeys?: string[];
};

function parseParam(value: string | null): string[] {
  if (!value) return [];
  return value.split(",").map((part) => decodeURIComponent(part.trim())).filter(Boolean);
}

function serializeParam(values: string[]): string | null {
  if (!values.length) return null;
  return values.map((v) => encodeURIComponent(v)).join(",");
}

function keysSignature(keys: string[]): string {
  return keys.join("\0");
}

function defaultsSignature(defaults?: Record<string, string[]>): string {
  if (!defaults) return "";
  return JSON.stringify(defaults);
}

function readValuesFromUrl(
  keys: string[],
  searchParams: URLSearchParams,
  defaults?: Record<string, string[]>
): SlicerValues {
  const out: SlicerValues = {};
  for (const key of keys) {
    const fromUrl = parseParam(searchParams.get(key));
    if (fromUrl.length > 0) {
      out[key] = fromUrl;
    } else if (defaults?.[key]?.length) {
      out[key] = [...defaults[key]];
    } else {
      out[key] = [];
    }
  }
  return out;
}

function buildSlicerUrl(pathname: string, keys: string[], values: SlicerValues): string {
  const params = new URLSearchParams();
  for (const key of keys) {
    const serialized = serializeParam(values[key] ?? []);
    if (serialized) {
      params.set(key, serialized);
    }
  }
  const qs = params.toString();
  return qs ? `${pathname}?${qs}` : pathname;
}

function slicerValuesEqual(a: SlicerValues, b: SlicerValues, keys: string[]): boolean {
  for (const key of keys) {
    const left = a[key] ?? [];
    const right = b[key] ?? [];
    if (left.length !== right.length) return false;
    for (let i = 0; i < left.length; i += 1) {
      if (left[i] !== right[i]) return false;
    }
  }
  return true;
}

export function usePageSlicers(keys: string[], options?: UsePageSlicersOptions) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const apiKeys = options?.apiKeys ?? keys;
  const defaults = options?.defaults;

  const keysSig = keysSignature(keys);
  const defaultsSig = defaultsSignature(defaults);
  const apiKeysSig = keysSignature(apiKeys);
  const searchParamsSig = searchParams.toString();

  const keysRef = useRef(keys);
  const defaultsRef = useRef(defaults);
  const apiKeysRef = useRef(apiKeys);
  const searchParamsRef = useRef(searchParams);
  keysRef.current = keys;
  defaultsRef.current = defaults;
  apiKeysRef.current = apiKeys;
  searchParamsRef.current = searchParams;

  const readFromUrl = useCallback(() => {
    return readValuesFromUrl(keysRef.current, searchParamsRef.current, defaultsRef.current);
  }, [searchParamsSig, keysSig, defaultsSig]);

  const [values, setValues] = useState<SlicerValues>(() => readFromUrl());
  const valuesRef = useRef(values);
  valuesRef.current = values;
  const syncingFromUrlRef = useRef(false);
  const userChangedRef = useRef(false);

  useEffect(() => {
    syncingFromUrlRef.current = true;
    userChangedRef.current = false;
    setValues((prev) => {
      const next = readFromUrl();
      return slicerValuesEqual(prev, next, keysRef.current) ? prev : next;
    });
  }, [readFromUrl]);

  useEffect(() => {
    if (syncingFromUrlRef.current) {
      syncingFromUrlRef.current = false;
      return;
    }
    if (!userChangedRef.current) {
      return;
    }
    userChangedRef.current = false;

    const nextUrl = buildSlicerUrl(pathname, keysRef.current, values);
    const currentUrl = `${pathname}${searchParamsSig ? `?${searchParamsSig}` : ""}`;
    if (nextUrl === currentUrl) {
      return;
    }

    startTransition(() => {
      router.replace(nextUrl, { scroll: false });
    });
  }, [values, pathname, keysSig, router, searchParamsSig]);

  const setSlicerValue = useCallback((key: string, value: string[]) => {
    userChangedRef.current = true;
    setValues((prev) => ({ ...prev, [key]: value }));
  }, []);

  const clearSlicer = useCallback(
    (key: string) => {
      setSlicerValue(key, []);
    },
    [setSlicerValue]
  );

  const clearAll = useCallback(() => {
    userChangedRef.current = true;
    const cleared: SlicerValues = {};
    for (const key of keysRef.current) {
      cleared[key] = [];
    }
    setValues(cleared);
  }, []);

  const toApiParams = useCallback((): Record<string, string[] | undefined> => {
    const out: Record<string, string[] | undefined> = {};
    for (const key of apiKeysRef.current) {
      const v = valuesRef.current[key];
      out[key] = v?.length ? v : undefined;
    }
    return out;
  }, [apiKeysSig]);

  const hasActiveSlicers = useMemo(
    () => keys.some((key) => (values[key]?.length ?? 0) > 0),
    [keysSig, values]
  );

  return {
    values,
    setSlicerValue,
    clearSlicer,
    clearAll,
    toApiParams,
    hasActiveSlicers,
  };
}

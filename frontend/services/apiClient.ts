"use client";

import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";
import toast from "react-hot-toast";
import { useAuthStore } from "@/stores/authStore";

const baseURL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

export const apiClient = axios.create({
  baseURL,
  headers: { "Content-Type": "application/json" },
  paramsSerializer: {
    serialize(params) {
      const searchParams = new URLSearchParams();
      for (const [key, value] of Object.entries(params)) {
        if (value === undefined || value === null) continue;
        if (Array.isArray(value)) {
          for (const item of value) {
            if (item !== undefined && item !== null) {
              searchParams.append(key, String(item));
            }
          }
        } else {
          searchParams.append(key, String(value));
        }
      }
      return searchParams.toString();
    },
  },
});

let refreshPromise: Promise<string | null> | null = null;

// Credential endpoints answer bad input with 401. That is not an expired session, so they must
// not trigger a token refresh, logout or redirect; their pages show the error themselves.
const CREDENTIAL_ENDPOINTS = /^\/?auth\/(login|mfa\/challenge|refresh|logout)(\?|$)/;

export function isCredentialEndpoint(url: string | undefined): boolean {
  if (!url) return false;
  const path = url.startsWith("http") ? new URL(url).pathname.replace(/^.*?\/api\/v1/, "") : url;
  return CREDENTIAL_ENDPOINTS.test(path);
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = useAuthStore.getState().accessToken;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  if (config.data instanceof FormData) {
    delete config.headers["Content-Type"];
  }
  return config;
});

apiClient.interceptors.response.use(
  (res) => res,
  async (error: AxiosError<{ detail?: string }>) => {
    const original = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    if (isCredentialEndpoint(original?.url)) {
      return Promise.reject(error);
    }
    if (error.response?.status === 401 && original && !original._retry) {
      original._retry = true;
      if (!refreshPromise) {
        refreshPromise = useAuthStore
          .getState()
          .refresh()
          .catch(() => null) // expired or revoked refresh token: fall through to logout
          .finally(() => {
            refreshPromise = null;
          });
      }
      const newToken = await refreshPromise;
      if (newToken) {
        original.headers.Authorization = `Bearer ${newToken}`;
        return apiClient(original);
      }
      await useAuthStore.getState().logout();
      if (typeof window !== "undefined") window.location.href = "/login?reason=session_expired";
      return Promise.reject(error);
    }
    const msg =
      (error.response?.data as { detail?: string })?.detail ??
      error.message ??
      "Request failed";
    toast.error(typeof msg === "string" ? msg : JSON.stringify(msg));
    return Promise.reject(error);
  }
);

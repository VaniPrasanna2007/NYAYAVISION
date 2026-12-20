import type {
  AuditLogEntry,
  LegalRule,
  RuleSetSnapshotSummary,
  RuleVersionRecord,
  SourceDocument,
  SystemSettings,
  TokenResponse,
  UserPublic,
  UserRole,
} from '../types/rule';
import { parseUtcTimestamp } from '../utils/dateTime';

const TOKEN_KEY = 'nyaya_vision_token';
const EXPIRY_KEY = 'nyaya_vision_expires_at';
const AUTH_SESSION_ID_KEY = 'nyaya_vision_auth_session_id';

let onSessionExpiredCallback: ((msg: string) => void) | null = null;

export function setOnSessionExpired(cb: ((msg: string) => void) | null): void {
  onSessionExpiredCallback = cb;
}

export function getAuthSessionId(): string | null {
  return localStorage.getItem(AUTH_SESSION_ID_KEY);
}

export function getStoredToken(): string | null {
  const token = localStorage.getItem(TOKEN_KEY);
  const exp = localStorage.getItem(EXPIRY_KEY);
  const expDt = parseUtcTimestamp(exp);
  if (token && expDt && Date.now() >= expDt.getTime()) {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EXPIRY_KEY);
    localStorage.removeItem(AUTH_SESSION_ID_KEY);
    return null;
  }
  return token;
}

export function getStoredTokenExpiry(): string | null {
  return localStorage.getItem(EXPIRY_KEY);
}

export function setStoredToken(token: string | null, expiresAt?: string | null): void {
  if (token) {
    const prevToken = localStorage.getItem(TOKEN_KEY);
    localStorage.setItem(TOKEN_KEY, token);
    if (expiresAt) localStorage.setItem(EXPIRY_KEY, expiresAt);
    if (prevToken !== token || !localStorage.getItem(AUTH_SESSION_ID_KEY)) {
      localStorage.setItem(
        AUTH_SESSION_ID_KEY,
        `authsess-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
      );
    }
  } else {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EXPIRY_KEY);
    localStorage.removeItem(AUTH_SESSION_ID_KEY);
  }
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && !(init.body instanceof FormData) && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(`/api/v1${path}`, { ...init, headers });
  if (res.status === 401 && path !== '/auth/login' && path !== '/auth/register') {
    setStoredToken(null);
    if (path !== '/auth/me' && onSessionExpiredCallback) {
      onSessionExpiredCallback('Your session has expired or was logged out. Please sign in again.');
    }
  }
  if (!res.ok) {
    let message =
      res.status >= 502
        ? 'NYAYA VISION backend service is temporarily unavailable. Please verify the API and MongoDB are running.'
        : `Request failed (${res.status})`;
    try {
      const err = await res.json();
      message = err.detail || err.message || message;
    } catch {
      if (res.status === 500) {
        message = 'Unable to reach NYAYA VISION backend server or database. Please verify both services are running.';
      }
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  registrationStatus: () => request<{ allow_self_registration: boolean }>('/auth/registration-status'),
  demoCredentials: () =>
    request<{ enabled: boolean; roles: Record<string, { email: string; password: string }> }>('/auth/demo-credentials'),
  register: (payload: {
    email: string;
    full_name: string;
    password: string;
    department?: string;
    account_type?: 'viewer' | 'consumer';
  }) => request<TokenResponse>('/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  login: (email: string, password: string, expectedRole?: 'inspector' | 'reviewer' | 'viewer' | 'consumer') =>
    request<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify(expectedRole ? { email, password, expected_role: expectedRole } : { email, password }),
    }),
  logout: () => request<{ status: string }>('/auth/logout', { method: 'POST' }),
  me: () => request<UserPublic>('/auth/me'),
  updateProfile: (payload: {
    full_name?: string;
    department?: string;
    preferred_language?: 'te' | 'en' | 'hi';
    voice_output_enabled?: boolean;
  }) => request<UserPublic>('/auth/me', { method: 'PATCH', body: JSON.stringify(payload) }),
  changePassword: (current_password: string, new_password: string) =>
    request<{ status: string }>('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password, new_password }),
    }),
  listRules: (params: Record<string, string>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v) qs.set(k, v);
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<LegalRule[]>(`/rules${suffix}`);
  },
  getRuleVersions: (ruleId: string) =>
    request<RuleVersionRecord[]>(`/rules/${encodeURIComponent(ruleId)}/versions`),
  createRule: (payload: Record<string, unknown>) =>
    request<LegalRule>('/rules', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateRule: (ruleId: string, payload: Record<string, unknown>) =>
    request<LegalRule>(`/rules/${encodeURIComponent(ruleId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  listSnapshots: () => request<RuleSetSnapshotSummary[]>('/rules/snapshots'),
  listSources: () => request<SourceDocument[]>('/rules/sources'),
  previewSourcePdf: async (filename: string) => {
    const token = getStoredToken();
    const res = await fetch(`/api/v1/rules/sources/download/${encodeURIComponent(filename)}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Failed to open preview for ${filename}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    window.open(url, '_blank', 'noopener,noreferrer');
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  },
  downloadSourcePdf: async (filename: string) => {
    const token = getStoredToken();
    const res = await fetch(`/api/v1/rules/sources/download/${encodeURIComponent(filename)}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`Failed to download ${filename}`);
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
};

export const adminApi = {
  listUsers: (params: { search?: string; role?: string; page?: number }) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.role) qs.set('role', params.role);
    if (params.page) qs.set('page', String(params.page));
    return request<{ items: UserPublic[]; total: number; page: number; total_pages: number }>(
      `/admin/users?${qs.toString()}`,
    );
  },
  createUser: (payload: {
    email: string;
    full_name: string;
    password: string;
    role: UserRole;
    department?: string;
  }) => request<UserPublic>('/admin/users', { method: 'POST', body: JSON.stringify(payload) }),
  updateUser: (
    userId: string,
    payload: { full_name?: string; role?: UserRole; department?: string; is_active?: boolean },
  ) =>
    request<UserPublic>(`/admin/users/${encodeURIComponent(userId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  getSettings: () => request<SystemSettings>('/admin/settings'),
  updateSettings: (payload: Partial<SystemSettings>) =>
    request<SystemSettings>('/admin/settings', { method: 'PATCH', body: JSON.stringify(payload) }),
  listAuditLogs: (params: { action?: string; actor_email?: string; page?: number }) => {
    const qs = new URLSearchParams();
    if (params.action) qs.set('action', params.action);
    if (params.actor_email) qs.set('actor_email', params.actor_email);
    if (params.page) qs.set('page', String(params.page));
    return request<{ items: AuditLogEntry[]; total: number; page: number; total_pages: number }>(
      `/admin/audit-logs?${qs.toString()}`,
    );
  },
};

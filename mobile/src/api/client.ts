import * as SecureStore from 'expo-secure-store';

const TOKEN_KEY = 'hazer.access-token';
const API_URL = (process.env.EXPO_PUBLIC_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '');

export type SessionUser = { id: number; email: string; display_name: string; role: 'admin' | 'user'; created_at: string };
export type AuthResult = { access_token: string; token_type: string; expires_in: number; user: SessionUser };

async function request<T>(path: string, options: RequestInit = {}, auth = true): Promise<T> {
  const token = auth ? await SecureStore.getItemAsync(TOKEN_KEY) : null;
  const response = await fetch(`${API_URL}/api/v1${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers
    }
  });
  if (!response.ok) {
    let message = `خطای سرور (${response.status})`;
    try { const data = await response.json(); message = data.detail || data.message || message; } catch {}
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  baseUrl: API_URL,
  saveToken: (token: string) => SecureStore.setItemAsync(TOKEN_KEY, token),
  clearToken: () => SecureStore.deleteItemAsync(TOKEN_KEY),
  getToken: () => SecureStore.getItemAsync(TOKEN_KEY),
  login: (email: string, password: string) =>
    request<AuthResult>('/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }, false),
  register: (email: string, password: string, display_name: string) =>
    request<AuthResult>('/auth/register', { method: 'POST', body: JSON.stringify({ email, password, display_name }) }, false),
  me: () => request<SessionUser>('/auth/me'),
  list: (resource: string) => request<any[]>(`/${resource}`),
  create: (resource: string, data: Record<string, unknown>) =>
    request<any>(`/${resource}`, { method: 'POST', body: JSON.stringify(data) }),
  evaluateRule: (rule_id: number, text: string) => request<any>('/rules/evaluate', { method: 'POST', body: JSON.stringify({ rule_id, text }) }),
  update: (resource: string, id: number, data: Record<string, unknown>) =>
    request<any>(`/${resource}/${id}`, { method: 'PATCH', body: JSON.stringify(data) }),
  remove: (resource: string, id: number) => request<void>(`/${resource}/${id}`, { method: 'DELETE' }),
  analytics: () => request<Record<string, number | string>>('/analytics/summary'),
  desktopSyncStatus: () => request<{updated_at:string|null;groups:number;rules:number;schedules:number;payload:Record<string,any>}>('/sync/desktop'),
  exportBackup: () => request<Record<string, any>>('/backup/export'),
  importBackup: (data: Record<string, any>) => request<Record<string, any>>('/backup/import', { method: 'POST', body: JSON.stringify(data) }),
  markNotificationRead: (id: number) => request(`/notifications/${id}/read`, { method: 'POST' }),
  registerDevice: (token: string, platform: 'ios' | 'android') =>
    request('/notifications/device', { method: 'POST', body: JSON.stringify({ token, platform }) }),
  testPush: () => request('/notifications/test', { method: 'POST' }),
  notifications: () => request<any[]>('/notifications'),
  forgotPassword: (email: string) =>
    request('/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) }, false),
  resetPassword: (token: string, new_password: string) =>
    request('/auth/reset-password', { method: 'POST', body: JSON.stringify({ token, new_password }) }, false)
};

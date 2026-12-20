import { getStoredToken } from './client';
import type {
  DashboardOverviewResponse,
  ReviewerOverviewResponse,
  WeeklyInspectionActivityResponse,
} from '../types/analytics';
import type { PaginatedProductsResponse, ProductRecord } from '../types/product';

async function jsonReq<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  const res = await fetch(`/api/v1${path}`, { ...init, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const analyticsApi = {
  getOverview: (params?: { date_from?: string; date_to?: string; category?: string; brand?: string }) => {
    const qs = new URLSearchParams();
    if (params?.date_from) qs.set('date_from', params.date_from);
    if (params?.date_to) qs.set('date_to', params.date_to);
    if (params?.category) qs.set('category', params.category);
    if (params?.brand) qs.set('brand', params.brand);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return jsonReq<DashboardOverviewResponse>(`/analytics/overview${suffix}`);
  },
  getWeeklyActivity: (weeks: 4 | 8 = 4) =>
    jsonReq<WeeklyInspectionActivityResponse>(`/analytics/weekly-activity?weeks=${weeks}`),
  getReviewerOverview: () => jsonReq<ReviewerOverviewResponse>('/analytics/reviewer-overview'),
};

export const productsApi = {
  list: (params: { search?: string; category?: string; page?: number; page_size?: number }) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.category) qs.set('category', params.category);
    if (params.page) qs.set('page', String(params.page));
    if (params.page_size) qs.set('page_size', String(params.page_size));
    return jsonReq<PaginatedProductsResponse>(`/products?${qs.toString()}`);
  },
  get: (productId: string) => jsonReq<ProductRecord>(`/products/${encodeURIComponent(productId)}`),
  create: (payload: { product_name: string; brand?: string; category: string; manufacturer?: string }) =>
    jsonReq<ProductRecord>('/products', { method: 'POST', body: JSON.stringify(payload) }),
  update: (productId: string, payload: { product_name?: string; brand?: string; category?: string; manufacturer?: string }) =>
    jsonReq<ProductRecord>(`/products/${encodeURIComponent(productId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
};

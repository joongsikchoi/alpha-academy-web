// 백엔드(FastAPI) 호출 공통 래퍼. VITE_API_BASE 기준, JWT access/refresh 보관, 401이면 refresh 후 1회 재시도.
const BASE = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '');
const KEY = 'alpha.auth';

export interface Tokens { access_token: string; refresh_token: string; expires_in: number }

export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) { super(message); }
}

type Listener = () => void;
const listeners = new Set<Listener>();
export const onAuthChange = (fn: Listener) => { listeners.add(fn); return () => listeners.delete(fn); };

export function getTokens(): Tokens | null {
  try { const s = localStorage.getItem(KEY); return s ? JSON.parse(s) : null; } catch { return null; }
}
export function setTokens(t: Tokens | null) {
  try { t ? localStorage.setItem(KEY, JSON.stringify(t)) : localStorage.removeItem(KEY); } catch { /* 저장 불가 */ }
  listeners.forEach((fn) => fn());
}

let refreshing: Promise<boolean> | null = null;
async function refresh(): Promise<boolean> {
  const t = getTokens();
  if (!t) return false;
  refreshing ??= fetch(`${BASE}/auth/refresh`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: t.refresh_token }),
  }).then(async (r) => {
    if (!r.ok) { setTokens(null); return false; }
    setTokens(await r.json()); return true;
  }).catch(() => false).finally(() => { refreshing = null; });
  return refreshing;
}

function message(status: number, body: any): string {
  const d = body?.detail;
  if (typeof d === 'string') return d;
  if (d && typeof d === 'object' && 'message' in d) return String(d.message);
  if (Array.isArray(d)) return '입력값을 확인해 주세요';
  if (status === 401) return '로그인이 필요합니다';
  return '요청을 처리하지 못했습니다';
}

export interface ReqOpts { method?: string; body?: unknown; query?: Record<string, unknown>; auth?: boolean }

export async function api<T>(path: string, o: ReqOpts = {}, retried = false): Promise<T> {
  const qs = o.query
    ? '?' + new URLSearchParams(Object.entries(o.query).filter(([, v]) => v !== undefined && v !== null && v !== '')
        .map(([k, v]) => [k, String(v)])).toString()
    : '';
  const headers: Record<string, string> = {};
  if (o.body !== undefined) headers['Content-Type'] = 'application/json';
  const t = getTokens();
  if (t && o.auth !== false) headers.Authorization = `Bearer ${t.access_token}`;
  let r: Response;
  try {
    r = await fetch(`${BASE}${path}${qs === '?' ? '' : qs}`, {
      method: o.method ?? 'GET', headers, body: o.body !== undefined ? JSON.stringify(o.body) : undefined,
    });
  } catch {
    serverState.set(false);
    throw new ApiError(0, '서버에 연결할 수 없어요. 운영 시간(평일 08:30~18:00)에 다시 시도해 주세요.');
  }
  serverState.set(true);
  if (r.status === 401 && t && !retried && path !== '/auth/refresh') {
    // 갱신이 거절돼 로그아웃됐으면 로그인 전 상태로 한 번 더 부른다(네트워크 오류면 토큰은 그대로)
    if (await refresh() || !getTokens()) return api<T>(path, o, true);
  }
  // 새 토큰으로도 401이면 없어진 계정이다. 토큰을 지우지 않으면 갱신이 끝없이 반복된다
  if (r.status === 401 && retried) setTokens(null);
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(r.status, message(r.status, body), body?.detail);
  return body as T;
}

// 서버 연결 상태(헤더 표시용). fetch 실패 = 오프라인(18시 이후 EC2 중지 포함)
export const serverState = (() => {
  let online: boolean | null = null;
  const subs = new Set<(v: boolean | null) => void>();
  return {
    get: () => online,
    set(v: boolean) { if (v !== online) { online = v; subs.forEach((f) => f(v)); } },
    subscribe(f: (v: boolean | null) => void) { subs.add(f); return () => { subs.delete(f); }; },
  };
})();

export async function checkHealth(): Promise<boolean> {
  try { const h = await api<{ status: string }>('/health', { auth: false }); return h.status === 'ok'; }
  catch { return false; }
}

/** 평일 08:30~18:00(KST) 밖이면 true. 서버가 꺼져 있을 가능성이 큰 시간 */
export function isOffHours(now = new Date()): boolean {
  const k = new Date(now.getTime() + (now.getTimezoneOffset() + 540) * 60000);
  const day = k.getDay(); const m = k.getHours() * 60 + k.getMinutes();
  return day === 0 || day === 6 || m < 510 || m >= 1080;
}

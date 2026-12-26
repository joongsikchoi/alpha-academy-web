// React 연결: 비동기 API 호출 훅, 로그인 상태, 서버 연결 상태
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { ApiError, getTokens, onAuthChange, serverState } from './client';
import { me } from './auth';
import type { User } from './types';

export interface Loaded<T> { data?: T; error?: ApiError | Error; loading: boolean; reload: () => void }

/** deps가 바뀌면 다시 부른다. fn이 null이면 부르지 않음(예: 비로그인) */
export function useApi<T>(fn: (() => Promise<T>) | null, deps: unknown[]): Loaded<T> {
  const [state, setState] = useState<{ data?: T; error?: Error; loading: boolean }>({ loading: !!fn });
  const [n, setN] = useState(0);
  const reload = useCallback(() => setN((x) => x + 1), []);
  useEffect(() => {
    if (!fn) { setState({ loading: false }); return; }
    let alive = true;
    setState((s) => ({ data: s.data, loading: true }));
    fn().then((data) => { if (alive) setState({ data, loading: false }); })
      .catch((error) => { if (alive) setState({ error, loading: false }); });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, n, !!fn]);
  return { ...state, reload } as Loaded<T>;
}

// ---- 로그인 상태 ----
let user: User | null = null;
let userFor: string | null = null;
const subs = new Set<() => void>();
const emit = () => subs.forEach((f) => f());
function loadUser() {
  const t = getTokens();
  const key = t?.refresh_token ?? null;
  if (key === userFor) return;
  userFor = key;
  user = null;
  emit();
  if (!t) return;
  me().then((u) => { if (userFor === key) { user = u; emit(); } }).catch(() => { /* 토큰 만료 등 */ });
}
onAuthChange(loadUser);
const snapshot = () => (getTokens() ? (user ?? 'pending') : null);
function subscribe(f: () => void) { subs.add(f); const off = onAuthChange(f); loadUser(); return () => { subs.delete(f); off(); }; }
/** null = 비로그인, 'pending' = 토큰 있음(사용자 정보 받는 중), User = 로그인 */
export function useAuth(): User | 'pending' | null {
  return useSyncExternalStore(subscribe, snapshot);
}
export function useLoggedIn() { return useAuth() !== null; }

export function useServerOnline() {
  return useSyncExternalStore(serverState.subscribe, serverState.get);
}

/** 컴포넌트가 사라진 뒤 setState 막기용 */
export function useAlive() {
  const r = useRef(true);
  useEffect(() => () => { r.current = false; }, []);
  return r;
}

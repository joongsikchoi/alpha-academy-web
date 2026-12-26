// 행동 기록: 모아 두었다가 묶어서 전송(로그인 상태일 때만)
import { api, getTokens } from './client';
import { newRef } from './ref';

type Ev = { client_ref: string; type: string; target?: string; props?: Record<string, unknown>; at: string };
let queue: Ev[] = [];
let timer: ReturnType<typeof setTimeout> | null = null;

export function track(type: string, target?: string, props?: Record<string, unknown>) {
  if (!getTokens()) return;
  queue.push({ client_ref: newRef(), type: type.slice(0, 30), target: target?.slice(0, 100), props, at: new Date().toISOString() });
  if (queue.length >= 20) void flush();
  else timer ??= setTimeout(() => void flush(), 10000);
}
export async function flush() {
  if (timer) { clearTimeout(timer); timer = null; }
  if (!queue.length || !getTokens()) return;
  const batch = queue; queue = [];
  try { await api('/me/events', { method: 'POST', body: { events: batch } }); }
  catch { queue = batch.concat(queue).slice(-500); } // 서버 꺼짐: 다음에 다시
}
if (typeof window !== 'undefined') window.addEventListener('pagehide', () => void flush());

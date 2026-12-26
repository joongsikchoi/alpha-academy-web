import { api, getTokens, setTokens, type Tokens } from './client';
import type { User } from './types';

export async function signup(email: string, password: string, nickname: string, consent: boolean) {
  setTokens(await api<Tokens>('/auth/signup', { method: 'POST', body: { email, password, nickname, consent }, auth: false }));
  return me();
}
export async function login(email: string, password: string) {
  setTokens(await api<Tokens>('/auth/login', { method: 'POST', body: { email, password }, auth: false }));
  return me();
}
export const logout = () => setTokens(null);
/** 회원 탈퇴: 서버의 계정과 기록을 모두 지운다 */
export async function withdraw() {
  await api<void>('/me', { method: 'DELETE' });
  setTokens(null);
}
export const isLoggedIn = () => getTokens() !== null;
export const me = () => api<User>('/auth/me');

/** Google 로그인 설정(백엔드 .env GOOGLE_CLIENT_ID). enabled=false면 버튼을 숨긴다 */
export const googleConfig = () => api<{ enabled: boolean; client_id: string | null }>('/auth/google/config', { auth: false });
/** Google 버튼이 준 ID 토큰으로 로그인. 처음이면 409 consent_required → consent=true로 다시 보낸다 */
export async function googleLogin(credential: string, consent = false) {
  setTokens(await api<Tokens>('/auth/google', { method: 'POST', body: { credential, consent }, auth: false }));
  return me();
}
/** 팝업(토큰 클라이언트)으로 받은 액세스 토큰으로 로그인 — 팀원 로그인 화면의 자체 버튼용 */
export async function googleLoginWithAccessToken(access_token: string, consent = false) {
  setTokens(await api<Tokens>('/auth/google', { method: 'POST', body: { access_token, consent }, auth: false }));
  return me();
}

// 로그인 사용자 저장 기능 (/me/*). 쓰기에는 client_ref(UUID)를 붙여 재전송 중복을 막는다.
import { api } from './client';
import { newRef } from './ref';
import type { Account, Basket, DiagnosisResult, Home, Note, Order, OrderStatus } from './types';

export const getHome = () => api<Home>('/me/home');
export const setLessonProgress = (id: number, status: 'started' | 'done') =>
  api<{ ok: true }>(`/me/lessons/${id}/progress`, { method: 'PUT', body: { status } });
export const attemptQuiz = (id: number, choice_idx: number) =>
  api<{ correct: boolean; answer_idx: number; explanation: string | null }>(`/me/quizzes/${id}/attempt`,
    { method: 'POST', body: { choice_idx } });

export const submitDiagnosis = (answers: number[]) =>
  api<DiagnosisResult>('/me/diagnosis', { method: 'POST', body: { client_ref: newRef(), answers } });
export const getDiagnosis = () => api<DiagnosisResult>('/me/diagnosis');

export const getBasket = () => api<Basket>('/me/basket');
export const putBasket = (items: { code: string; weight: number }[]) =>
  api<Basket>('/me/basket', { method: 'PUT', body: { items } });

/** 노트는 거래가 아니라 종목(code)·페르소나 단위. 4주 뒤 회고 */
export const createNote = (body: string, code?: string | null, persona_id?: string | null, order_id?: number | null) =>
  api<Note>('/me/notes', { method: 'POST', body: { client_ref: newRef(), body, code: code ?? null, persona_id: persona_id ?? null, order_id: order_id ?? null } });
export const editNote = (id: number, body: string) => api<Note>(`/me/notes/${id}`, { method: 'PUT', body: { body } });
export const listNotes = () => api<Note[]>('/me/notes');
export const getNote = (id: number) => api<Note>(`/me/notes/${id}`);
export const reviewNote = (id: number, review_body: string) =>
  api<Note>(`/me/notes/${id}/review`, { method: 'PUT', body: { review_body } });
export const deleteNote = (id: number) => api<void>(`/me/notes/${id}`, { method: 'DELETE' });

// 가상 매매: 가격은 보내지 않는다. 서버가 15:30 기준 종가로 체결(수수료 0.25%)
export const getAccount = () => api<Account>('/me/vt/account');
export const placeOrder = (code: string, side: 'buy' | 'sell', qty: number, memo = '', client_ref = newRef()) =>
  api<Order>('/me/vt/orders', { method: 'POST', body: { client_ref, code, side, qty, memo } });
export const resetVtAccount = () => api<{ ok: true }>('/me/vt/reset', { method: 'POST' });
export const listOrders = (status?: OrderStatus) => api<Order[]>('/me/vt/orders', { query: { status } });
export const cancelOrder = (id: number) => api<Order>(`/me/vt/orders/${id}`, { method: 'DELETE' });

export const ORDER_STATUS_LABEL: Record<OrderStatus, string> = {
  pending: '체결 대기', filled: '연습 체결', rejected: '거절', cancelled: '취소',
};
export const getLessonProgress = () =>
  api<CourseProgress[]>('/me/lessons/progress');
export interface CourseProgress { lesson_id: number; course_key: string | null; status: 'started' | 'done'; pages: string[];
  last_position: string | null; updated_at: string; completed_at: string | null }
export const putCourseProgress = (key: string, body: { status: 'started' | 'done'; pages: string[]; last_position: string | null }) =>
  api<{ ok: true }>(`/me/courses/${key}/progress`, { method: 'PUT', body });
export const resetLessonProgress = () => api<void>('/me/lessons/progress', { method: 'DELETE' });

// 투자 노트(실제 거래 직접 입력). 수정·삭제 때 previous(마지막 updated)가 다르면 409
export type JournalRow = { id: string; date: string; code: string; name: string; side: '매수' | '매도'; price: number; qty: number; total: number;
  reason: string; basis: string; plan: string; created: string; updated: string };
export type JournalBody = { date: string; code: string; side: '매수' | '매도'; price: number; qty: number; reason: string; basis: string; plan: string };
export const listJournal = () => api<JournalRow[]>('/me/journal');
export const createJournal = (b: JournalBody, client_ref: string) => api<JournalRow>('/me/journal', { method: 'POST', body: { ...b, client_ref } });
export const editJournal = (id: string, b: JournalBody, client_ref: string, previous?: string) =>
  api<JournalRow>(`/me/journal/${id}`, { method: 'PUT', body: { ...b, client_ref, previous: previous ?? null } });
export const deleteJournalRow = (id: string, previous?: string) => api<void>(`/me/journal/${id}`, { method: 'DELETE', query: { previous } });
export const resetJournalRows = () => api<void>('/me/journal', { method: 'DELETE' });

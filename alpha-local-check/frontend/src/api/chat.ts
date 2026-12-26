// 투자자 탐구 챗봇(/chat). 백엔드가 alpha-persona-gemini 챗봇을 불러 답한다. 꺼져 있으면 /chat/status.enabled=false
import { api } from './client';

export type ChatStatus = { enabled: boolean; reason: string | null; setup?: string | null; personas: Record<string, string>; disclaimer: string };
export type ChatAnswer = { persona_id: string; persona_name: string; answer: string; blocked: boolean; checked: boolean;
  seconds: number | null; turn: number; disclaimer: string };
export const getChatStatus = () => api<ChatStatus>('/chat/status', { auth: false });
export const askChat = (persona_id: string, question: string, session_id: string) =>
  api<ChatAnswer>('/chat', { method: 'POST', body: { persona_id, question, session_id } });
export const resetChat = (session_id: string) => api<void>(`/chat/${encodeURIComponent(session_id)}`, { method: 'DELETE' });

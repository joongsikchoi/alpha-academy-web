// 백엔드 응답 타입 (backend/app/routers/*.py 기준, 2026-11-30)
import type { PersonaId } from './ids';

export interface Notices { disclaimer: string; past_performance: string; persona: string }
export interface Source { title: string; url: string }

export interface PersonaRef {
  id: PersonaId; name: string; track: 'fundamental' | 'quant'; org: string; tagline: string;
  image_key: string | null; card_image_key: string | null; sort_order: number;
}
export interface PersonaFull extends PersonaRef {
  bio: string | null; philosophy: string | null; data_note: string | null;
  profile_vector: number[] | null; learning_path: number[] | null;
}
/** 게시된 AI 결과. 이번 범위(AI 제외)에서는 비어 있을 수 있음 → 화면은 자리만 유지 */
export interface AiItem<C = Record<string, any>> {
  id: number; kind: string; persona_id: PersonaId | null; code: string | null; item_key: string | null;
  as_of: string; content: C; published_at: string | null;
}
export interface PersonaDetail extends PersonaFull {
  faq: AiItem<{ question: string; answer: string; sources?: Source[] }>[];
  backtest?: AiItem | null; past_performance_notice?: string; persona_note: string; login_required?: boolean;
}

export interface LastPrice { date: string; close: number; change_pct: number | null }
export interface Stock { code: string; name: string; market: string | null; sector: string | null; is_listed: boolean; last?: LastPrice | null }
export type StockDetail = Stock
export interface StockPage { total: number; page: number; items: Stock[] }
export type Candle = [date: string, open: number, high: number, low: number, close: number, volume: number];
export interface Candles { code: string; fields: string[]; rows: Candle[] }
export interface Financial {
  year: number; disclosed: string; standard: '연결' | '별도';
  revenue: number | null; assets: number | null; capex: number | null; ppe: number | null;
  operating_income?: number | null; net_income?: number | null; liabilities?: number | null; equity?: number | null;
  /** 보통주 주당 현금배당금(원). 배당 없음 0, 자료 없음 null */
  dps?: number | null; fy_end?: string;
  /** 주당배당금 > 기준 종가: 자료 오류 가능성으로 dps·dividend_yield를 숨김 */
  dividend_hidden?: boolean;
  /** ROE(%) = 당기순이익 ÷ 자본총계(기말) × 100 */
  roe?: number | null;
  /** 배당수익률(%) = 주당 현금배당금 ÷ 결산기준일 종가 × 100 */
  dividend_yield?: number | null; base_close?: { date: string; close: number } | null;
}
/** 월말 지표(KRX). 적자·미산출이면 per/pbr/bps가 null */
export interface Metric {
  date: string; marcap: number; shares: number; per: number | null; pbr: number | null; bps: number | null;
}
/** as_of까지 공개된 자료만 */
export interface StockProfile {
  code: string; name: string; market: string | null; sector: string | null; as_of: string; overview: string;
  classification_note: string; financials: Financial[]; metric: Metric | null;
  source: { financials: string; metric: string };
  formulas?: { roe: string; dividend_yield: string };
}
export interface MarketTrend {
  code: string; sector: string | null; as_of: string; source: string; note: string;
  items: {
    date: string; indices: Record<string, { close: number; change_pct: number | null }>;
    breadth: { up: number; down: number; flat: number };
    sector: { sector: string; avg_change_pct: number; count: number } | null;
  }[];
}
export interface Disclosure { rcept_no: string; date: string; title: string; url: string }

export interface OpinionCard {
  persona: PersonaRef; card: AiItem | null; quant: AiItem | null; meets_criteria: boolean | null;
}
export interface Opinions {
  code: string; criteria_met: number; criteria_known: number; cards: OpinionCard[]; login_required?: boolean;
  disclaimer: string; persona_note: string;
}

export interface IndexRow {
  index: string; date: string; close: number; change_pct: number | null;
  open?: number | null; high?: number | null; low?: number | null; volume?: number | null;
}
/** payload는 collect_market.py가 만든 시장 요약(지수·상승/하락 수·공시 등) */
export interface MarketToday { date: string; is_today: boolean; [k: string]: any }

export interface BriefingItem { persona: PersonaRef; briefing: AiItem | null; is_today: boolean }
export interface Briefings { date: string; items: BriefingItem[]; disclaimer: string }

export interface Lesson {
  id: number; category: string; persona_id: PersonaId | null; title: string; summary: string | null;
  minutes: number | null; sort_order: number; body_md?: string;
}
export interface Quiz {
  id: number; lesson_id: number; question: string; choices: string[]; answer_idx: number; explanation: string | null;
}
export interface LessonDetail extends Lesson { quizzes: Quiz[] }
export interface GlossaryTerm { id: number; term: string; definition: string }
export interface DiagnosisConfig {
  items: { id: number; sort_order: number; question: string; options: { label: string; vector: number[] }[] }[];
  personas: Record<PersonaId, number[] | null>; method: string;
}

// ---- 로그인 사용자 ----
export interface User { id: number; email: string; nickname: string }
export interface DiagnosisResult {
  id: number; created_at: string; top_persona: PersonaId;
  ranking: { persona_id: PersonaId; similarity: number }[];
  learning_path: { id: number; title: string }[]; note: string;
}
export interface Home {
  nickname: string; resume: { lesson_id: number; title: string; status: string } | null;
  review: { quiz_id: number; lesson_id: number; question: string }[]; lessons_done: number;
  diagnosis: DiagnosisResult | null;
}
export interface BasketSummary {
  count: number; top_weight: number; top3_weight: number; hhi: number; effective_n: number;
  sectors: { sector: string; weight: number }[]; max_sector: string | null; warnings: string[];
}
export interface Basket {
  items: { code: string; name: string; sector: string | null; weight: number }[];
  summary: BasketSummary; disclaimer: string;
}
export interface Note {
  id: number; client_ref: string; code: string | null; persona_id: PersonaId | null; order_id: number | null; body: string;
  created_at: string; review_due: string; review_ready: boolean; review_body: string | null; reviewed_at: string | null;
  disclosures_between?: { date: string; title: string; url: string }[];
  price_between?: { from: [string, number]; to: [string, number] };
}

export type OrderStatus = 'pending' | 'filled' | 'rejected' | 'cancelled';
export interface Order {
  id: number; client_ref: string; code: string; side: 'buy' | 'sell'; qty: number; status: OrderStatus;
  reject_reason: string | null; memo: string | null; fill_date: string; created_at: string; badge: string;
  fill?: { price: number; fee: number; trade_date: string };
}
export interface Holding {
  code: string; name: string; qty: number; avg_price: number; last_close: number; close_date: string | null;
  value: number; pnl_pct: number;
}
export interface Account {
  badge: string; initial_cash: number; cash: number; stock_value: number; total: number; total_pnl_pct: number;
  pending_orders: number; holdings: Holding[]; rule: string; disclaimer: string;
  history: { time: string; date: string | null; cash: number; total: number }[];
}

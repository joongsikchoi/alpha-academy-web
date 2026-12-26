// 과거 시뮬레이션 GET /sim (backend/docs/과거시뮬레이션-API.md). 매수·관망·매도 라벨 없음.
import { api, ApiError } from './client';
import type { PersonaRef } from './types';

export type SimPersona =
  | { persona: PersonaRef; track: 'fundamental'; type: 'commentary'; as_of: string | null;
      commentary: { text: string; points: string[]; sources: { title: string; url: string }[] } | null }
  | { persona: PersonaRef; track: 'quant'; type: 'condition'; rule: string; as_of: string | null;
      condition_met: boolean | null; label: '조건 충족' | '조건 미충족' | '그 시점 결과 없음' };
export interface SimResult {
  end_date: string; end_close: number; price_change_pct: number; after_fee_pct: number;
  practice: { amount: number; qty: number; buy_amount: number; buy_fee: number; sell_amount: number; sell_fee: number;
              pnl: number; pnl_pct: number | null };
  index: { code: 'KOSPI' | 'KOSDAQ'; base_close: number; end_close: number; change_pct: number; diff_pct_point: number } | null;
  high: { date: string; close: number }; low: { date: string; close: number };
  path: { fields: ['date', 'close', 'index_close']; rows: [string, number, number | null][] };
  disclosures: { date: string; title: string; url: string }[];
}
export interface SimResponse {
  code: string; name: string; market: string | null; stage: 'before' | 'result';
  requested_date: string; base_date: string; base_date_note: string | null; base_close: number;
  rule: { price: string; weeks: number; fee_rate: number }; personas: SimPersona[]; login_required?: boolean; result: SimResult | null;
  notices: { disclaimer: string; past_performance: string; persona: string };
}
export type SimErrorCode = 'future_date' | 'no_data' | 'no_base_price' | 'result_not_ready' | 'no_end_price' | 'too_early';

export const getSim = (code: string, date: string, reveal: boolean, weeks = 4, amount?: number) =>
  api<SimResponse>('/sim', { query: { code, date, reveal, weeks, amount } });

/** 랜덤 시작: 일봉이 있는 종목과 4주 뒤 결과까지 있는 기준일을 서버가 고른다 */
export const getRandomSim = (weeks = 4) =>
  api<{ code: string; name: string; market: string | null; date: string; weeks: number }>('/sim/random', { query: { weeks }, auth: false });

/** 422 detail → 화면 문구 */
export function simErrorText(e: unknown): string {
  if (!(e instanceof ApiError)) return '결과를 불러오지 못했어요';
  const d = e.detail as { error?: SimErrorCode; latest_selectable_date?: string } | undefined;
  switch (d?.error) {
    case 'future_date': return '오늘 이후 날짜는 고를 수 없어요';
    case 'too_early': return '2023년 1월 1일 이후 날짜만 고를 수 있어요';
    case 'no_data': return '고를 수 있는 기간이 아니에요';
    case 'no_base_price': return '그날은 거래되지 않았어요';
    case 'result_not_ready': return d.latest_selectable_date
      ? `4주 뒤 결과가 아직 없어요. ${d.latest_selectable_date} 이전 날짜를 골라 주세요` : '4주 뒤 결과가 아직 없어요';
    case 'no_end_price': return '4주 뒤에 거래정지 상태였어요';
    default: return e.message;
  }
}

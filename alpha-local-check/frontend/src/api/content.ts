// 로그인 없이 읽는 API (게시분만). 종목 의견·페르소나 FAQ는 로그인해야 내용이 온다(login_required). 논쟁은 로그인한 뒤에만 부른다
import { api } from './client';
import type {
  Briefings, Candles, DiagnosisConfig, Disclosure, GlossaryTerm, IndexRow, Lesson, LessonDetail, MarketToday, MarketTrend,
  Opinions, PersonaDetail, PersonaRef, StockDetail, StockPage, StockProfile, AiItem,
} from './types';

export const getStocks = (o: { q?: string; market?: string; sector?: string; codes?: string[]; page?: number; size?: number; hasPrice?: boolean } = {}) =>
  api<StockPage>('/stocks', { query: { q: o.q, market: o.market, sector: o.sector, codes: o.codes?.join(','),
    page: o.page ?? 1, size: o.size ?? 50, with_price: true, has_price: o.hasPrice || undefined }, auth: false });
export const getSectors = () => api<{ sector: string; count: number }[]>('/stocks/sectors', { auth: false });
export const getStock = (code: string) => api<StockDetail>(`/stocks/${code}`, { auth: false });
/** 차트 기간은 1·3·5년 */
export const getCandles = (code: string, years: 1 | 3 | 5 = 1) =>
  api<Candles>(`/stocks/${code}/candles`, { query: { years }, auth: false });
export const getDisclosures = (code: string, start?: string, end?: string, limit = 50) =>
  api<Disclosure[]>(`/stocks/${code}/disclosures`, { query: { start, end, limit }, auth: false });
/** 기업 개요·재무·월말 지표. asOf까지 공개된 자료만(비우면 오늘) */
export const getStockProfile = (code: string, asOf?: string) =>
  api<StockProfile>(`/stocks/${code}/profile`, { query: { as_of: asOf }, auth: false });
/** asOf까지 최근 거래일의 지수·등락 종목 수·업종 평균 등락 */
export const getMarketTrend = (code: string, asOf?: string, days = 5) =>
  api<MarketTrend>(`/stocks/${code}/market-trend`, { query: { as_of: asOf, days }, auth: false });
export const getOpinions = (code: string) => api<Opinions>(`/stocks/${code}/opinions`);

export const getMarketToday = () => api<MarketToday>('/market/today', { auth: false });
export const getIndices = (days = 365) => api<IndexRow[]>('/market/indices', { query: { days }, auth: false });

export const getPersonas = () => api<PersonaRef[]>('/personas', { auth: false });
export const getPersona = (id: string) => api<PersonaDetail>(`/personas/${id}`);
export const getBriefings = () => api<Briefings>('/briefings/today', { auth: false });
export const getDebates = (limit = 10) => api<AiItem[]>('/debates', { query: { limit } });

export const getLessons = (category?: string) => api<Lesson[]>('/lessons', { query: { category }, auth: false });
export const getLesson = (id: number) => api<LessonDetail>(`/lessons/${id}`, { auth: false });
export const getGlossary = (q?: string) => api<GlossaryTerm[]>('/glossary', { query: { q }, auth: false });
export const getDiagnosisConfig = () => api<DiagnosisConfig>('/diagnosis/config', { auth: false });
export const getMarketDisclosures = (date?: string, limit = 50) =>
  api<{ date: string | null; items: (import('./types').Disclosure & { code: string; name: string })[] }>(
    '/market/disclosures', { query: { date, limit }, auth: false });
export const getMarketSummary = (date: string) => api<MarketToday>(`/market/summary/${date}`, { auth: false });

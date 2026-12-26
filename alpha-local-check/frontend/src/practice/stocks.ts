// 실습실 종목 자료. 백엔드(/stocks, /stocks/{code}/candles·disclosures·opinions)에서 받아 팀원 화면이 쓰던 모양으로 바꾼다.
// 재무·월말 지표·개요는 /stocks/{code}/profile. 서버에 없는 값(ROE·배당수익률 등)은 '—'로 둔다.
import {getCandles,getDisclosures,getOpinions,getStock as fetchStock,getStockProfile,getStocks} from '../api/content'
import {toUiPersonaId} from '../api/ids'
import type {Stock as ApiStock,StockProfile} from '../api/types'
import {useApi} from '../api/hooks'
import {marketName,type Bar,type Item,type Market} from '../sim/data'
import {investors} from '../explore/investors'
export type {Bar}
export type Stock={
 id:string;code:string;name:string;english:string;market:Market;industry:string;
 logo:string|null;overview:string;business:string;info:string;last?:{date:string;close:number;change_pct:number|null}|null
}
export function toStock(s:ApiStock):Stock{
 return {id:s.code,code:s.code,name:s.name,english:'',market:marketName(s.market),industry:s.sector||'—',logo:null,
  overview:'',business:'—',info:'—',last:s.last??null}
}
/** 종목 목록(검색). 서버에서 최대 50개씩 받는다 */
export async function searchStocks(q:string,market?:'코스피'|'코스닥',codes?:string[]){
 if(codes&&!codes.length)return []
 const r=await getStocks({q:q.trim()||undefined,market:market==='코스닥'?'KOSDAQ':market==='코스피'?'KOSPI':undefined,codes,size:50})
 return r.items.map(toStock)
}
/** 종목 탐색 목록: 한 페이지(50개)와 전체 개수 */
export async function searchStockPage(q:string,market:'코스피'|'코스닥'|undefined,codes:string[]|undefined,page:number){
 if(codes&&!codes.length)return {items:[] as Stock[],total:0}
 const r=await getStocks({q:q.trim()||undefined,market:market==='코스닥'?'KOSDAQ':market==='코스피'?'KOSPI':undefined,codes,size:50,page})
 return {items:r.items.map(toStock),total:r.total}
}
const stockCache=new Map<string,Promise<Stock|undefined>>()
export function loadStock(code:string){
 if(!stockCache.has(code))stockCache.set(code,fetchStock(code).then(toStock).catch(e=>{stockCache.delete(code);if(e?.status===404)return undefined;throw e}))
 return stockCache.get(code)!
}
export const useStock=(code:string|null)=>useApi(code?()=>loadStock(code):null,[code])
const barCache=new Map<string,Promise<Bar[]>>()
/** 일봉(최대 5년). 같은 종목은 한 번만 받는다 */
export function loadBars(code:string){
 if(!barCache.has(code))barCache.set(code,getCandles(code,5).then(c=>c.rows.map(([date,open,high,low,close,volume])=>({stockId:code,date,open,high,low,close,volume}))).catch(e=>{barCache.delete(code);throw e}))
 return barCache.get(code)!
}
export const useBars=(code:string|null)=>useApi(code?()=>loadBars(code):null,[code])
export type Quote={stockId:string;asOf:string;price:number;previousClose:number;change:number;changeRate:number;volume:number;marketCap:number|null}
export function quoteFrom(code:string,bars:Bar[]):Quote|null{
 const last=bars.at(-1),previous=bars.at(-2)
 if(!last)return null
 const prev=previous?.close??last.close,change=last.close-prev
 return {stockId:code,asOf:last.date+'T15:30:00+09:00',price:last.close,previousClose:prev,change,changeRate:prev?100*change/prev:0,volume:last.volume,marketCap:null}
}
/** 목록의 최근 종가(서버 계산)로 만든 시세 */
export function listQuote(s:Stock){
 const l=s.last
 if(!l)return null
 const rate=l.change_pct??0,prev=l.close/(1+rate/100)
 return {price:l.close,change:l.close-prev,changeRate:rate,asOf:l.date}
}
const profileCache=new Map<string,Promise<StockProfile>>()
/** 기업 개요·재무·월말 지표(오늘까지 공개분) */
export function loadProfile(code:string){
 if(!profileCache.has(code))profileCache.set(code,getStockProfile(code).catch(e=>{profileCache.delete(code);throw e}))
 return profileCache.get(code)!
}
export const useProfile=(code:string)=>useApi(()=>loadProfile(code),[code])
export const metricHelp:Record<string,string>={
 marketCap:'주가에 발행 주식 수를 곱한 금액입니다. 최근 월말 기준입니다.',volume:'해당 거래일에 거래된 주식 수입니다.',per:'주가가 주당순이익의 몇 배인지 나타냅니다.',
 bps:'회사의 순자산을 주식 수로 나눈 주당순자산입니다.',pbr:'주가가 주당순자산의 몇 배인지 나타냅니다.',roe:'자기자본에 비해 얼마의 순이익을 냈는지 보여줍니다.',dividendYield:'주가에 대한 주당 연간 배당금의 비율입니다.'
}
/** 종목 공시(OpenDART). 뉴스는 수집하지 않는다 */
export async function loadNews(code:string,end?:string,start?:string):Promise<(Item&{stockId:string})[]>{
 const rows=await getDisclosures(code,start,end,50)
 return rows.map(d=>({id:d.rcept_no,stockId:code,type:'공시',title:d.title,summary:'',source:'OpenDART',date:d.date+'T00:00:00+09:00',url:d.url}))
}
export type AnalysisSource={title:string;url?:string}
export type StockAnalysis={stockId:string;personaId:string;text:string|null;asOf:string;status:'ready'|'pending'|'insufficient'|'login';sources:AnalysisSource[];points:string[];meetsCriteria:boolean|null;updatedAt:string;writer:string}
const pct=(v:unknown)=>v==null||v===''?'—':Number(v).toFixed(1)
function quantLine(q:Record<string,unknown>|undefined,asOf?:string):string|null{
 if(!q)return null
 if('rule_condition_met' in q)return `[사실 · 규칙 계산 ${asOf}] 20일 고가 돌파 조건 ${q.rule_condition_met?'충족':'미충족'} · 데이터 점검 ${q.data_check_ok?'통과':'미통과'}`
 if('combo_score' in q)return `[사실 · 규칙 계산 ${asOf}] 결합 점수 ${pct(q.combo_score)} (가치 백분위 ${pct(q.value_pct100)} · 모멘텀 백분위 ${pct(q.mom_pct100)}), 기준은 70 이상`
 return null
}
const WRITER:Record<string,string>={gemini:'Gemini 해설',claude:'Claude 해설',rule:'규칙 계산'}
/** 게시 시각(UTC) → 한국 날짜 YYYY-MM-DD */
const kstDate=(iso?:string|null)=>iso?new Date(new Date(iso).getTime()+9*3600e3).toISOString().slice(0,10):''
/** 6인 의견(관리자 승인 게시본만). 없으면 '분석 준비 중' */
export async function loadAnalyses(code:string):Promise<StockAnalysis[]>{
 const r=await getOpinions(code)
 return investors.map(p=>{
  const c=r.cards.find(x=>toUiPersonaId(x.persona.id)===p.id),item=c?.card??c?.quant
  const content=(item?.content??{}) as {text?:string;summary?:string;sources?:AnalysisSource[];points?:string[];meets_criteria?:boolean|null;writer?:string;rule_only?:boolean}
  // 퀀트 2인: 해설 카드 문장 + 최신 규칙 계산 결과 한 줄(카드가 없으면 계산 결과만)
  const q=quantLine(c?.quant?.content,c?.quant?.as_of)
  const text=content.text??content.summary??(q?q:null)
  const points=[...(q&&text!==q?[q]:[]),...(content.points??[])]
  return {stockId:code,personaId:p.id,text,asOf:item?.as_of??'',status:text?'ready':r.login_required?'login':'pending',sources:(content.sources??[]).filter(s=>s?.title),points,meetsCriteria:c?.meets_criteria??content.meets_criteria??null,
   updatedAt:kstDate(item?.published_at)||item?.as_of||'',writer:WRITER[content.writer??(content.rule_only?'rule':c?.quant?'rule':'gemini')]??''}
 })
}

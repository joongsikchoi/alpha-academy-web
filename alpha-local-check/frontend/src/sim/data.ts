// 과거 시뮬레이션 자료: 종목·일봉·공시는 백엔드, 4주 뒤 결과와 페르소나 해설은 GET /sim(reveal=true)에서 받는다.
// 내 판단 기록(Run)은 팀원 설계대로 이 브라우저에 저장한다.
import {getCandles,getDisclosures,getMarketTrend,getStockProfile,getStocks} from '../api/content'
import {getRandomSim,getSim,simErrorText} from '../api/sim'
import {toUiPersonaId} from '../api/ids'
import {newRef} from '../api/ref'
export {personaBackground} from './palette'

export type Mode='직접 선택'|'랜덤 선택'
export type Decision='매수'|'관망'|'매도'
export type Market='코스피'|'코스닥'|'코넥스'
export type Stock={id:string;name:string;code:string;market:Market;dates:string[]}
export type Bar={stockId:string;date:string;open:number;high:number;low:number;close:number;volume:number}
export type Item={id:string;date:string;source:string;type:string;title:string;summary:string;url:string|null}
export type Run={
 id:string;userId:null;stockId:string;name?:string;market?:Market;mode:Mode;date:string;cutoff:string;resultDate:string;status:'진행 중'|'완료';
 decision:Decision|null;reason:string;createdAt:string;submittedAt:string|null;change?:number
}
type Analysis={personaId:string;simulationId:string;signal:string;summary:string;detail:string;points?:string[];sources:string[];status:'예시 분석'|'데이터 부족'}
export type SimulationResult={
 future:Bar[];basePrice:number;endPrice:number;change:number;endDate:string;news:Item[];analyses:Analysis[];
 reflection:{focus:string;questions:string[]}
}

export function shiftDate(date:string,days:number){
 const d=new Date(date+'T00:00:00Z')
 d.setUTCDate(d.getUTCDate()+days)
 return d.toISOString().slice(0,10)
}
export const marketName=(m:string|null):Market=>m==='KOSDAQ'?'코스닥':m==='KONEX'?'코넥스':'코스피'
/** 종목 검색(최대 20개). dates는 고를 때 따로 받는다 */
export async function searchStocks(q:string):Promise<Stock[]>{
 const r=await getStocks({q:q.trim()||undefined,size:20,hasPrice:true})
 return r.items.map(s=>({id:s.code,code:s.code,name:s.name,market:marketName(s.market),dates:[]}))
}
const barCache=new Map<string,Promise<Bar[]>>()
function bars5y(code:string){
 if(!barCache.has(code))barCache.set(code,getCandles(code,5).then(c=>c.rows.map(([date,open,high,low,close,volume])=>({stockId:code,date,open,high,low,close,volume}))).catch(e=>{barCache.delete(code);throw e}))
 return barCache.get(code)!
}
/** 고를 수 있는 기준 날짜: 거래일이면서 4주(28일) 뒤 결과가 이미 있는 날 */
/** 운영 DB 시세가 약 5년치라 2023-01-01 이전은 고를 수 없다(백엔드 services/sim.py EARLIEST와 같게) */
export const SIM_EARLIEST='2023-01-01'
export async function selectableDates(code:string){
 const bars=await bars5y(code),last=bars.at(-1)?.date
 if(!last)return []
 const limit=shiftDate(last,-28)
 return bars.map(b=>b.date).filter(d=>d<=limit&&d>=SIM_EARLIEST)
}
export async function randomScenario(){
 const r=await getRandomSim(4)
 return {stockId:r.code,name:r.name,market:marketName(r.market),date:r.date}
}
/** 기준일까지의 자료만(일봉·공시·재무·월말 지표·시장 동향). 뉴스는 수집하지 않는다.
 * 재무·동향을 못 받아도 차트와 판단은 할 수 있게 null로 둔다 */
export async function getPast(run:Run){
 const all=await bars5y(run.stockId)
 const bars=all.filter(b=>b.date<=run.date&&b.date>=shiftDate(run.date,-202))
 const [profile,trend]=await Promise.all([getStockProfile(run.stockId,run.date).catch(()=>null),getMarketTrend(run.stockId,run.date).catch(()=>null)])
 const disclosures:Item[]=(await getDisclosures(run.stockId,shiftDate(run.date,-180),run.date,30)).map(d=>({id:d.rcept_no,date:d.date+'T00:00:00+09:00',source:'OpenDART',type:'공시',title:d.title,summary:'',url:d.url}))
 return {stock:{id:run.stockId,code:run.stockId,name:run.name??run.stockId,market:run.market??'코스피',dates:[]} as Stock,bars,disclosures,profile,trend}
}

const key='alpha-sim-runs-v1'
let memory:Run[]=[]
let useMemory=false
function records():Run[]{
 if(!useMemory)try{
  const raw=localStorage.getItem(key)
  if(!raw)return []
  const rows:unknown=JSON.parse(raw)
  if(Array.isArray(rows))return rows.filter((r):r is Run=>r&&typeof r.id==='string'&&typeof r.reason==='string'&&['진행 중','완료'].includes(r.status)&&/^\d{6}$/.test(r.stockId))
 }catch{useMemory=true}
 return memory
}
function write(record:Run){
 memory=[record,...records().filter(row=>row.id!==record.id)]
 if(!useMemory)try{localStorage.setItem(key,JSON.stringify(memory))}catch{useMemory=true}
 return record
}
export function getHistory(){return records().sort((a,b)=>b.createdAt.localeCompare(a.createdAt))}
export function getRun(id:string){return records().find(r=>r.id===id)}
export function startRun(stock:{stockId:string;name:string;market:Market},date:string,mode:Mode):Run{
 return write({id:newRef(),stockId:stock.stockId,name:stock.name,market:stock.market,date,userId:null,mode,cutoff:date+'T15:30:00+09:00',resultDate:shiftDate(date,28),status:'진행 중',decision:null,reason:'',createdAt:new Date().toISOString(),submittedAt:null})
}
function editable(id:string){
 const r=getRun(id)
 if(!r||r.status!=='진행 중')throw new Error('진행 중인 기록을 찾을 수 없습니다.')
 return r
}
export function saveDraft(id:string,decision:Decision|null,reason:string){return write({...editable(id),decision,reason})}
export async function submitRun(id:string,decision:Decision|null,reason:string){
 const run=editable(id)
 if(!decision||!reason.trim())throw new Error('판단과 근거를 입력해 주세요.')
 return write({...run,decision,reason,status:'완료',submittedAt:new Date().toISOString()})
}
// 판단을 제출한 뒤에만 4주 뒤 결과를 요청한다(서버 GET /sim?reveal=true).
export async function getResult(id:string):Promise<SimulationResult>{
 const run=getRun(id)
 if(!run||run.status!=='완료')throw new Error('판단을 제출한 뒤 확인할 수 있습니다.')
 let sim
 try{sim=await getSim(run.stockId,run.date,true)}catch(e){throw new Error(simErrorText(e))}
 const r=sim.result!
 const future=(await bars5y(run.stockId)).filter(b=>b.date>sim.base_date&&b.date<=r.end_date)
 const analyses:Analysis[]=sim.personas.map(p=>{
  const personaId=toUiPersonaId(p.persona.id)
  if(sim.login_required)return {personaId,simulationId:run.id,signal:'',summary:'로그인하면 이 시점의 해설을 볼 수 있어요.',detail:'',sources:[],status:'데이터 부족'}
  if(p.type==='condition')return {personaId,simulationId:run.id,signal:p.label,summary:p.rule,detail:p.condition_met==null?'그 시점에 게시된 규칙 결과가 없어요.':p.rule+' 조건을 '+(p.condition_met?'충족했어요.':'충족하지 않았어요.'),sources:p.as_of?[p.as_of+' 기준']:[],status:p.condition_met==null?'데이터 부족':'예시 분석'}
  const c=p.commentary
  return {personaId,simulationId:run.id,signal:'',summary:c?.text??'그 시점에 게시된 해설이 없어요.',detail:c?.points.join('\n')??'',points:c?.points??[],sources:c?.sources.map(s=>s.title)??[],status:c?'예시 분석':'데이터 부족'}
 })
 const news:Item[]=r.disclosures.map((d,i)=>({id:run.stockId+'-'+d.date+'-'+i,date:d.date+'T00:00:00+09:00',type:'공시',title:d.title,summary:'',source:'OpenDART',url:d.url}))
 const result={future,basePrice:sim.base_close,endPrice:r.end_close,change:r.price_change_pct,endDate:r.end_date,news,analyses,
  reflection:{focus:run.reason,questions:['예상한 수요가 늦게 나타난다면 판단 근거 중 무엇을 다시 확인할까요?','가격 흐름과 기업 정보를 각각 따로 읽으면 어떤 차이가 보일까요?']}}
 if(run.change!==result.change)write({...run,change:result.change})
 return result
}

export function clearSimulationHistory(){localStorage.removeItem(key);memory=[];useMemory=false}

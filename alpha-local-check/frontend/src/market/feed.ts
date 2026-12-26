// 시장 브리핑: 지수·등락 종목 수·업종 등락(/market/today, /market/summary/{날짜}) + 그날 DART 공시(/market/disclosures)
// + 검수 후 게시된 4인 해설(/briefings/today). 뉴스 수집은 확장이라 '주요 소식'은 공시 목록으로 대신한다.
import {getBriefings,getMarketDisclosures,getMarketSummary,getMarketToday} from '../api/content'
import {ApiError} from '../api/client'
import type {MarketToday} from '../api/types'
import {investors} from '../explore/investors'
import {toUiPersonaId} from '../api/ids'
export const categories=['전체','실적','주주환원','자금 조달','계약·투자','합병·분할','지배구조','기타'] as const
/** 공시 제목으로 섹션을 나눈다(논쟁 주제와 같은 6분류 + 기타) */
const SECTION_RULES:[string,RegExp][]=[
 ['실적',/실적|매출액|영업(실적|이익|\(잠정\))|손익구조|결산|잠정/],
 ['주주환원',/배당|자기주식|자사주|소각|주주환원/],
 ['자금 조달',/유상증자|무상증자|전환사채|신주인수권|교환사채|사채권|증권신고서|투자설명서|차입|담보|채무보증/],
 ['계약·투자',/단일판매|공급계약|수주|신규시설|투자|유형자산|양수|양도|취득|처분/],
 ['합병·분할',/합병|분할|인수|영업양수|주식교환|공개매수/],
 ['지배구조',/최대주주|대표이사|임원|이사회|주주총회|소유상황|지분|특정증권|의결권|정관/],
]
export function sectionOf(title:string){return SECTION_RULES.find(([,rx])=>rx.test(title))?.[0]??'기타'}
export type News={id:string;type:'뉴스'|'공시';category:string;title:string;summary:string;bullets:string[];source:string;published:string;url:string|null;importance:number|null;companies:string[];fullText?:string[];excerpt?:string;licensed?:boolean;media?:{url:string;alt:string}[];oneSentence?:string}
export type Analysis={id:string;summaryId:string;personaId:string;lens:string;text:string;asOf:string;status:'ready'|'pending'}
export type Edition={id:string;date:string;isToday:boolean;summary:string[];keywords:string[];updated:string;featuredId:string|null;news:News[];analyses:Analysis[];source:string;market:MarketToday}
export function todayKST(){return new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())}
export function marketLink(state:Record<string,string>){
 const query=new URLSearchParams(state).toString()
 // 라우터(readRoute)는 한글 그룹 이름만 읽으므로 '#/market'이 아니라 '#/시장 브리핑'으로 보낸다(12-04 수정)
 return '#/'+encodeURIComponent('시장 브리핑')+(query?'?'+query:'')
}
const pct=(v:number|null|undefined)=>v==null?'—':(v>0?'+':'')+v.toFixed(2)+'%'
export function summaryLines(m:MarketToday):string[]{
 const idx=Object.entries((m.indices??{}) as Record<string,{close:number;change_pct:number|null}>).map(([k,v])=>`${k} ${v.close.toLocaleString('ko-KR')} (${pct(v.change_pct)})`)
 const b=m.breadth as {up:number;down:number;flat:number}|undefined
 const sec=(m.sector_moves??[]) as {sector:string;avg_change_pct:number}[]
 const lines=[]
 if(idx.length)lines.push(idx.join(' · '))
 if(b)lines.push(`오른 종목 ${b.up.toLocaleString()}개, 내린 종목 ${b.down.toLocaleString()}개, 보합 ${b.flat.toLocaleString()}개`)
 if(sec.length>1)lines.push(`업종 평균 등락: 높은 쪽 ${sec.slice(0,2).map(s=>s.sector+' '+pct(s.avg_change_pct)).join(', ')} / 낮은 쪽 ${sec.slice(-2).map(s=>s.sector+' '+pct(s.avg_change_pct)).join(', ')}`)
 if(m.disclosure_count!=null)lines.push(`이날 수집된 공시 ${m.disclosure_count}건`)
 return lines
}
/** 게시된 4인 해설. 실패해도 시장 요약은 보여 주도록 빈 배열 */
export async function getAnalyses(editionId:string):Promise<Analysis[]>{
 try{
  const r=await getBriefings()
  return r.items.filter(i=>i.briefing).map(i=>{const b=i.briefing!,c=b.content as {text?:string;lens?:string}
   const personaId=toUiPersonaId(i.persona.id)
   return {id:String(b.id),summaryId:editionId,personaId,lens:c.lens??investors.find(p=>p.id===personaId)?.lens??'',text:String(c.text??''),asOf:b.as_of,status:'ready' as const}})
 }catch{return []}
}
/** date가 오늘이면 가장 최근 수집일을 보여 준다(오늘 수집 전·주말 대비). 해설은 최신 판, 또는 기준일이 같은 판에 붙인다 */
export async function getEdition(date:string):Promise<Edition|null>{
 let m:MarketToday
 const latest=date===todayKST()
 try{m=latest?await getMarketToday():{...(await getMarketSummary(date)),is_today:false}}
 catch(e){if(e instanceof ApiError&&e.status===404)return null;throw e}
 const d=await getMarketDisclosures(m.date,3000)
 const news:News[]=d.items.map((x,i)=>({id:x.rcept_no,type:'공시',category:sectionOf(x.title),title:`${x.name} · ${x.title}`,summary:'',bullets:[x.title],source:'OpenDART',published:x.date+'T00:00:00+09:00',url:x.url,importance:100-i,companies:[x.code]}))
 const sec=(m.sector_moves??[]) as {sector:string}[]
 const id='edition-'+m.date
 return {id,date:m.date,isToday:!!m.is_today,summary:summaryLines(m),keywords:sec.slice(0,3).map(s=>s.sector).filter(s=>s!=='기타'),updated:m.date,featuredId:news[0]?.id??null,news,
  // 지난 날짜를 골라도 그날 기준일로 게시된 해설은 보여 준다(홈 '자세히 보기'가 날짜를 붙여 오므로, 12-04 수정)
  analyses:(await getAnalyses(id)).filter(a=>latest||a.asOf===m.date),source:String(m.source??'네이버 금융 일봉 · OpenDART'),market:m}
}
/** 해설 기준일이 시장 자료와 다르면 그 사실을 알려 준다(새 해설이 아직 게시되지 않은 날). 같으면 null */
export function staleNotice(edition:Edition):string|null{
 const old=[...new Set(edition.analyses.filter(a=>a.asOf!==edition.date).map(a=>a.asOf))].sort()
 return old.length?`${edition.date} 해설은 준비 중이에요. 그 전까지 ${old.join(', ')} 기준 해설을 보여 드려요. 해설 속 숫자는 위 요약과 다를 수 있어요.`:null
}
export const newsPageSize=5
/** 페이지 번호 줄: 현재 페이지 주변만 보여 준다(공시가 많은 날은 100페이지가 넘는다) */
export function pageWindow(page:number,pages:number,size=10):number[]{
 const start=Math.max(1,Math.min(page-Math.floor(size/2),pages-size+1))
 return Array.from({length:Math.min(size,pages)},(_,i)=>start+i)
}
export function selectNews(edition:Edition,category:string,sort:string){
 return edition.news.filter(n=>category==='전체'||n.category===category).sort((a,b)=>b.published.localeCompare(a.published)||b.id.localeCompare(a.id))
}

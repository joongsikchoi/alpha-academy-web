import {useLayoutEffect} from 'react'
import {ArrowLeft,ArrowRight,ExternalLink} from 'lucide-react'
import {categories,marketLink,pageWindow,selectNews,staleNotice,todayKST,newsPageSize,type Edition,type News} from './feed'
import {useEdition} from './live'
import {PageHeading,PersonaColumn} from './Shared'
import {Dashboard} from './Dashboard'
import {investors} from '../explore/investors'
import './market.css'

const scrollPositions=new Map<string,number>()
function NewsDetail({edition,news,back,state}:{edition?:Edition;news?:News;back:string;state:Record<string,string>}){
 const paragraphs=news?.licensed?news.fullText:undefined
 return <main className="mb-page mb-detail mb-fade"><a className="mb-back" href={back}><ArrowLeft size={16}/> 오늘의 시장 이슈로 돌아가기</a>
 {news&&edition?<><header><b className="mb-category">{news.category}</b><h1>{news.title}</h1><p>{news.source} · 접수일 {news.published.slice(0,10)}</p></header>
 <div className="mb-article"><article><h2>{news.type==='공시'?'공시 정보':'기사 본문'}</h2>{paragraphs?.length?paragraphs.map(t=><p key={t}>{t}</p>):<><p>{news.excerpt||news.summary||news.bullets[0]}</p><small>{news.type==='공시'?'공시 본문은 DART 원문에서 확인할 수 있어요.':'기사 전문은 제공되지 않습니다.'}</small></>}
 <footer>출처 · {news.source}</footer>
 {news.url&&/^https?:\/\//i.test(news.url)?<a href={news.url} target="_blank" rel="noopener noreferrer">{news.type==='공시'?'DART 공시 원문 보기':'원문 보기'} <ExternalLink size={14}/></a>:<small>등록된 원문 링크가 없습니다.</small>}</article>
 <section className="mb-summary"><h2>핵심 요약</h2><ul>{news.bullets.map(b=><li key={b}>{b}</li>)}</ul>{news.oneSentence&&<><h3>한 문장으로 정리하면</h3><p>{news.oneSentence}</p></>}</section></div>
 <section className="mb-section"><h2>다른 주요 뉴스</h2>{edition.news.filter(n=>n.id!==news.id).slice(0,3).map(n=><a className="mb-row" key={n.id} href={marketLink({...state,news:n.id})}>{n.title}<ArrowRight size={16}/></a>)}</section><small>출처 · {news.source}</small></>:<p className="mb-state">해당 뉴스를 찾을 수 없습니다.</p>}</main>
}

function IssueBody({edition,params,date}:{edition:Edition|null|undefined;params:URLSearchParams;date:string}){
 const category=categories.find(c=>c===params.get('category'))||'전체',sort='latest'
 const news=edition?selectNews(edition,category,sort):[],pages=Math.max(1,Math.ceil(news.length/newsPageSize))
 const page=Math.min(pages,Math.max(1,parseInt(params.get('page')||'1',10)||1))
 const state={date,category,sort,page:String(page)},back=marketLink(state),newsId=params.get('news')||params.get('issue'),persona=params.get('persona')
 const update=(change:Record<string,string>)=>{location.hash=marketLink({...state,page:'1',...change})}
 useLayoutEffect(()=>{
  if(newsId||!edition)return
  if(persona){document.getElementById('opinion-'+persona)?.focus();return}
  const position=scrollPositions.get(back)
  if(position!==undefined)window.scrollTo({top:position,behavior:'instant'})
 },[back,newsId,persona,edition?.id]) // 자동 갱신으로 edition 객체만 바뀔 때는 스크롤을 옮기지 않는다
 if(newsId)return <NewsDetail edition={edition??undefined} news={edition?.news.find(n=>n.id===newsId)} back={back} state={state}/>
 const prefix=edition?.isToday?'오늘':edition?edition.date:'오늘'
 const views=edition?.analyses.filter(v=>v.summaryId===edition.id&&v.status==='ready')||[],stale=edition?staleNotice(edition):null
 return <main className="mb-page"><PageHeading title="오늘의 시장 이슈" description="오늘의 주요 뉴스와 시장을 바라보는 다양한 관점을 확인하세요." date={date} onDate={date=>update({date})}/>
 {!edition?<p className="mb-state">해당 날짜의 시장 자료가 없어요. 거래일을 골라 보세요.</p>:<>
 {edition.date!==date&&<p className="mb-asof">가장 최근 수집일({edition.date}) 기준이에요. 평일 15:50 이후 그날 자료가 들어와요.</p>}
 <section className="mb-summary"><small>DAILY MARKET ISSUE</small><h2>{prefix}의 시장 한눈에 보기</h2>{edition.summary.length?edition.summary.map(s=><p key={s}>{s}</p>):<p>요약할 시장 자료가 없어요.</p>}<div className="mb-keywords">{edition.keywords.map(k=><b key={k}>#{k}</b>)}</div><small>자료 기준 {edition.date} · {edition.source} · 사실 요약이며 해설·전망이 아니에요</small></section>
 <section><h2>{prefix}의 시장을 바라보는 네 가지 관점</h2><p>같은 시장 상황을 서로 다른 투자 철학으로 살펴보세요.</p>{stale&&<p className="mb-asof">{stale}</p>}<div className="mb-two">{investors.slice(0,4).map(p=>{const v=views.find(v=>v.personaId===p.id);return <PersonaColumn key={p.id} id={p.id} lens={v?.lens??p.philosophy}><p>{v?.text||'아직 게시된 해설이 없어요.'}</p>{v&&v.asOf!==edition.date&&<small>{v.asOf} 기준</small>}</PersonaColumn>})}</div><small>실제 투자자의 발언이 아닌 투자 철학을 기반으로 구성한 교육용 AI 견해입니다.</small></section>
 <section className="mb-feed mb-section"><div className="mb-head"><h2>주요 뉴스</h2><small>최신순</small></div><div className="mb-filters">{categories.map(c=><button key={c} aria-pressed={category===c} onClick={()=>update({category:c})}>{c}</button>)}</div>
 <p className="mb-asof">주요 뉴스는 OpenDART 공시예요. 평일 15:50 장 마감 뒤 하루 한 번 모아서, 지금은 {edition.date} 공시를 보여 드려요. 오늘 장중에 나온 공시는 장 마감 뒤에 들어와요.</p><small>전체 {news.length}건 · {page} / {pages} 페이지</small>{news.slice((page-1)*newsPageSize,page*newsPageSize).map(n=><a className="mb-row" key={n.id} href={marketLink({...state,news:n.id})} onClick={()=>scrollPositions.set(back,window.scrollY)}><div><div className="mb-meta"><b>{n.category}</b> · {n.source} · {n.published.slice(0,10)}</div><h3>{n.title}</h3>{n.summary&&<p>{n.summary}</p>}</div><ArrowRight size={18}/></a>)}{!news.length&&<p className="mb-state">해당 조건에 맞는 뉴스가 없습니다.</p>}
 {pages>1&&<nav aria-label="뉴스 페이지" className="mb-filters mb-pages">{page>1&&<button aria-label="이전 페이지" onClick={()=>update({page:String(page-1)})}>이전</button>}{pageWindow(page,pages).map(n=><button key={n} aria-label={n+'페이지'} aria-current={n===page?'page':undefined} aria-pressed={n===page} onClick={()=>update({page:String(n)})}>{n}</button>)}{page<pages&&<button aria-label="다음 페이지" onClick={()=>update({page:String(page+1)})}>다음</button>}</nav>}</section></>}</main>
}
function IssuePage({params,date}:{params:URLSearchParams;date:string}){
 const r=useEdition(date)
 if(r.loading&&!r.data)return <main className="mb-page"><div className="mb-skeleton" role="status" aria-label="시장 이슈를 불러오는 중"/></main>
 if(r.error)return <main className="mb-page"><div className="mb-state" role="alert">시장 자료를 불러오지 못했어요. <button onClick={r.reload}>다시 시도</button></div></main>
 return <IssueBody edition={r.data} params={params} date={date}/>
}
export function MarketBriefingPage({name}:{name:string}){
 const params=new URLSearchParams(location.hash.split('?')[1]),today=todayKST(),raw=params.get('date')||today
 const date=/^\d{4}-\d{2}-\d{2}$/.test(raw)&&raw<=today?raw:today
 if(name==='오늘의 브리핑')return <Dashboard date={date}/>
 return <IssuePage params={params} date={date}/>
}

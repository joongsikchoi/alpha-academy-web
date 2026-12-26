import {useState,useSyncExternalStore} from 'react'
import {Heart,Search,X} from 'lucide-react'
import {searchStockPage,listQuote,useStock,type Stock} from './stocks'
import {useApi} from '../api/hooks'
import {explore,trade,stockLink,money,signed,direction} from './links'
import {useFavorites,toggleFavorite} from './store'
import {StockDetail} from './StockDetail'
import {InvestmentNotes} from '../notes/InvestmentNotes'
import {TradingPage} from './TradingPage'
import './practice.css'

export function Favorite({code,name,full=false}:{code:string;name?:string;full?:boolean}){
 const active=!!useFavorites()[code],[err,setErr]=useState(false)
 const label=active?'관심 종목 등록됨':'관심 종목 추가'
 return <><button className="pr-heart" aria-label={label+(name?' · '+name:'')} aria-pressed={active} onClick={async e=>{e.stopPropagation();try{await toggleFavorite(code);setErr(false)}catch{setErr(true)}}}><Heart key={String(active)} size={19} fill={active?'currentColor':'none'}/>{full&&label}</button>{err&&<small role="alert">관심 종목을 저장할 수 없습니다.</small>}</>
}
const listChanged='practice-list-changed'
function subscribeList(notify:()=>void){
 window.addEventListener('hashchange',notify)
 window.addEventListener(listChanged,notify)
 return ()=>{window.removeEventListener('hashchange',notify);window.removeEventListener(listChanged,notify)}
}
function Explorer(){
 const hash=useSyncExternalStore(subscribeList,()=>location.hash)
 const [path,search]=hash.split('?'),paramsFromUrl=new URLSearchParams(search)
 const query=paramsFromUrl.get('q')||''
 const filter=path.endsWith('/'+encodeURIComponent('내 바구니'))?'관심 종목':paramsFromUrl.get('filter')||'전체'
 const favorites=useFavorites(),favoriteCodes=Object.keys(favorites)
 const page=Math.max(1,parseInt(paramsFromUrl.get('page')||'1',10)||1)
 const result=useApi(()=>searchStockPage(query,filter==='코스피'||filter==='코스닥'?filter:undefined,filter==='관심 종목'?favoriteCodes:undefined,page),[query,filter,page,filter==='관심 종목'?favoriteCodes.join():''])
 const items=result.data?.items??[],pages=Math.max(1,Math.ceil((result.data?.total??0)/50))
 function params(q:string,f:string,pg=1){const p=new URLSearchParams();if(q)p.set('q',q);if(f!=='전체')p.set('filter',f);if(pg>1)p.set('page',String(pg));return p}
 function update(q:string,f:string,pg=1){const p=params(q,f,pg);if(pg>1)window.scrollTo({top:0});history.replaceState(null,'',explore+(p.size?'?'+p:''));window.dispatchEvent(new Event(listChanged))}
 function link(s:Stock){return stockLink(s.code,params(query,filter,page))}
 return <><header><h1>종목 탐색</h1><p>관심 있는 기업을 찾아보고, 배운 투자 지식을 직접 활용해 보세요.</p></header>
 <div className="pr-search"><Search size={21}/><input aria-label="종목명 또는 종목 코드 검색" placeholder="종목명 또는 종목 코드를 검색해 보세요." value={query} onChange={e=>update(e.target.value,filter)}/>{query&&<button aria-label="검색어 삭제" onClick={()=>update('',filter)}><X size={18}/></button>}</div>
 <div className="pr-tabs">{['전체','코스피','코스닥','관심 종목'].map(f=><button key={f} aria-pressed={filter===f} onClick={()=>update(query,f)}>{f==='관심 종목'?<>{f} ({Object.keys(favorites).length})</>:f}</button>)}</div>
 {result.error?<div className="pr-empty"><h3>종목을 불러오지 못했어요.</h3><button onClick={result.reload}>다시 시도</button></div>:!result.data?<p role="status">불러오는 중이에요.</p>:items.length?<div className="pr-scroll"><table><thead><tr>{['종목명','업종','현재가','등락률','관심 종목'].map(s=><th key={s}>{s}</th>)}</tr></thead><tbody>{items.map(s=>{const qt=listQuote(s);return <tr key={s.id} onClick={()=>location.hash=link(s)} className="pr-row"><td><a href={link(s)} onClick={e=>e.stopPropagation()}><b>{s.name}</b></a><small>{s.code} · {s.market}</small></td><td>{s.industry}</td><td>{qt?money(qt.price):'—'}</td><td className={qt?direction(qt.change):''}>{qt?signed(qt.changeRate)+'%':'—'}</td><td><Favorite code={s.code} name={s.name}/></td></tr>})}</tbody></table></div>:<div className="pr-empty">{filter==='관심 종목'&&!Object.keys(favorites).length?<><Heart/><h3>아직 등록한 관심 종목이 없어요.</h3><p>하트를 눌러 관심 있는 종목을 등록해 보세요.</p></>:<><h3>검색 결과가 없어요.</h3><p>다른 종목명이나 종목 코드로 검색해 보세요.</p></>}</div>}
 {pages>1&&<nav className="pr-tabs pr-pages" aria-label="종목 목록 페이지"><button disabled={page<=1} onClick={()=>update(query,filter,page-1)}>이전</button><span>{page} / {pages} 페이지 · 전체 {result.data?.total.toLocaleString('ko-KR')}개</span><button disabled={page>=pages} onClick={()=>update(query,filter,page+1)}>다음</button></nav>}
 <small className="pr-foot">최근 거래일 종가 기준 · 실시간 주가 아님</small></>
}
export function PracticeLayout({name}:{name:string}){
 const params=new URLSearchParams(location.hash.split('?')[1]),trading=name==='보유 자산'
 const legacy=location.hash.split('?')[0].split('/').pop()
 if(legacy===encodeURIComponent('페르소나 관점 차트')){params.set('stock','005930');params.set('tab','페르소나 분석')}
 const code=params.get('stock'),found=useStock(code),stock=found.data?.code===code?found.data:undefined
 return <main className="destination practice"><aside className="pr-side"><b>가상 매매</b><a aria-current={!trading?'page':undefined} href={explore}>종목 탐색</a><a aria-current={trading?'page':undefined} href={trade}>보유 자산</a></aside><div className="pr-content">{trading?<InvestmentNotes tradeId={params.get('trade')}>{open=><TradingPage code={params.get('code')} openReview={open}/>}</InvestmentNotes>:stock?<StockDetail key={stock.id} stock={stock} params={params}/>:code&&!found.error&&found.loading?<p role="status">불러오는 중이에요.</p>:code?<p>종목을 찾을 수 없습니다. <a href={explore}>종목 탐색으로 돌아가기</a></p>:<Explorer/>}</div></main>
}

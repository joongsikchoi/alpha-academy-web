import {useState} from 'react'
import {Check,NotebookPen,Search,X} from 'lucide-react'
import {explore,money} from '../practice/links'
import type {Account} from '../practice/account'
import {displayDay,tradingDay} from './dates'

export function RecordList({account,open}:{account:Account;open:(id:string)=>void}){
 const [search,setSearch]=useState(''),[period,setPeriod]=useState(0),[status,setStatus]=useState('전체 기록')
 const [side,setSide]=useState('전체'),[sort,setSort]=useState('최신순'),[requested,setPage]=useState(1)
 const today=tradingDay(new Date().toISOString()),cutoff=new Date(today)
 const day=cutoff.getUTCDate()
 cutoff.setUTCDate(1);cutoff.setUTCMonth(cutoff.getUTCMonth()-period+1,0)
 cutoff.setUTCDate(Math.min(day,cutoff.getUTCDate()))
 const start=cutoff.toISOString().slice(0,10)
 const q=search.trim().toLowerCase()
 const rows=account.trades.filter(t=>t.status==='filled').filter(t=>{
  const written=!!account.notes?.[t.id]?.body.trim()
  return (!period||tradingDay(t.time)>=start)&&(side==='전체'||side===t.side)&&
   (status==='전체 기록'||(status==='작성 완료')===written)&&
   [t.code,t.name].some(v=>v?.toLowerCase().includes(q))
 }).sort((a,b)=>(a.time.localeCompare(b.time))*(sort==='최신순'?-1:1))
 const pages=Math.max(1,Math.ceil(rows.length/15)),page=Math.min(requested,pages)
 function filter<T>(set:(v:T)=>void,v:T){set(v);setPage(1)}
 return <><h1>투자 노트</h1><p>지난 매매를 돌아보고 나만의 투자 기준을 만들어 보세요.</p>
 <div className="in-filters"><label className="in-search"><Search size={18}/><input aria-label="종목명 또는 종목 코드 검색" placeholder="종목명 또는 종목 코드 검색" value={search} onChange={e=>filter(setSearch,e.target.value)}/>{search&&<button aria-label="검색어 삭제" onClick={()=>filter(setSearch,'')}><X size={16}/></button>}</label>
 <select aria-label="거래 기간" value={period} onChange={e=>filter(setPeriod,+e.target.value)}>{[0,1,3,6].map(m=><option value={m} key={m}>{m?'최근 '+m+'개월':'전체 기간'}</option>)}</select>
 <select aria-label="노트 작성 상태" value={status} onChange={e=>filter(setStatus,e.target.value)}>{['전체 기록','작성 완료','미작성'].map(v=><option key={v}>{v}</option>)}</select></div>
 <div className="in-tabs">{['전체','매수','매도'].map(v=><button key={v} aria-pressed={v===side} onClick={()=>filter(setSide,v)}>{v}</button>)}<select aria-label="정렬" value={sort} onChange={e=>filter(setSort,e.target.value)}><option>최신순</option><option>오래된 순</option></select></div>
 {rows.length?<><div className="in-table"><table><thead><tr>{['거래 날짜','종목명','구분','수량','체결 가격','노트 상태',''].map(v=><th key={v}>{v}</th>)}</tr></thead><tbody>{rows.slice((page-1)*15,page*15).map(t=>{
 const written=!!account.notes?.[t.id]?.body.trim()
 return <tr key={t.id} onClick={()=>open(t.id)}><td>{displayDay(t.time)}</td><td><b>{t.name??t.code}</b><small>{t.code}</small></td><td data-side={t.side}>{t.side}</td><td>{t.qty.toLocaleString()}주</td><td>{money(t.price)}</td><td><span className={written?'in-written':''}>{written?<Check size={15}/>:<NotebookPen size={15}/>} {written?'작성 완료':'미작성'}</span></td><td><button data-trade={t.id} onClick={e=>{e.stopPropagation();open(t.id)}}>{written?'보기':'작성'}</button></td></tr>
 })}</tbody></table></div><nav className="in-pages" aria-label="기록 페이지"><button disabled={page===1} onClick={()=>setPage(page-1)}>이전</button>{Array.from({length:pages},(_,i)=>i+1).filter(n=>n===1||n===pages||Math.abs(page-n)<=2).map(n=><button key={n} aria-current={n===page?'page':undefined} onClick={()=>setPage(n)}>{n}</button>)}<button disabled={page===pages} onClick={()=>setPage(page+1)}>다음</button></nav></>:<div className="in-empty"><NotebookPen size={32}/><h2>{account.trades.length?'조건에 해당하는 기록이 없어요.':'아직 투자 기록이 없어요.'}</h2><p>{account.trades.length?'검색어나 필터를 변경해 보세요.':'가상 매매를 시작하고 나만의 투자 노트를 작성해 보세요.'}</p>{!account.trades.length&&<a className="in-primary" href={explore}>가상 매매 시작하기</a>}</div>}
 <small>실습실 가상 매매의 연습 체결 기록입니다.</small></>
}

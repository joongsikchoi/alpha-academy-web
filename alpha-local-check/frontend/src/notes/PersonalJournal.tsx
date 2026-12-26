import {Fragment,useEffect,useRef,useState} from 'react'
import {ChevronDown,Plus,Search,NotebookPen} from 'lucide-react'
import {JournalForm,Slide} from './JournalForm'
import {useAuth} from '../api/hooks'
import {deleteJournal,format,readJournal,sections,journalKey,today,type JournalEntry} from './journalStore'
import './journal.css'

function cutoff(months:number){
 const date=new Date(today()),day=date.getUTCDate()
 date.setUTCDate(1);date.setUTCMonth(date.getUTCMonth()-months+1,0);date.setUTCDate(Math.min(day,date.getUTCDate()))
 return date.toISOString().slice(0,10)
}
export function PersonalJournal(){
 const [rows,setRows]=useState<JournalEntry[]>([]),[loadError,setLoadError]=useState(false),[status,setStatus]=useState('')
 const [creating,create]=useState(false),[formKey,newForm]=useState(0),[expanded,expand]=useState(''),[editing,edit]=useState(''),dirty=useRef(false)
 const [query,setQuery]=useState(''),[period,setPeriod]=useState(0),[side,setSide]=useState('전체 거래'),[sort,setSort]=useState('최신순'),[requested,setPage]=useState(1)
 const [deleting,setDeleting]=useState<JournalEntry>(),confirm=useRef<HTMLDialogElement>(null),user=useAuth()
 function abandon(){return !dirty.current||window.confirm('저장하지 않은 투자 기록이 있어요. 작성을 취소하시겠어요?')}
 function close(){if(!abandon())return false;dirty.current=false;create(false);edit('');return true}
 function changeFilter(fn:()=>void){if(editing&&!close())return;fn();setPage(1);expand('')}
 useEffect(()=>{
  let alive=true
  function reload(){readJournal().then(r=>{if(alive){setRows(r);setLoadError(false)}},()=>{if(alive)setLoadError(true)})}
  function storage(){}
  function leave(e:Event){if(!dirty.current)return;if(e.type==='beforeunload'){e.preventDefault();(e as BeforeUnloadEvent).returnValue='';return}
   if(!abandon()){e.preventDefault();history.replaceState(history.state,'',(e as CustomEvent<HashChangeEvent>).detail.oldURL)}}
  reload();window.addEventListener(journalKey,reload);window.addEventListener('storage',storage);window.addEventListener('aa-before-route',leave);window.addEventListener('beforeunload',leave)
  return ()=>{alive=false;window.removeEventListener(journalKey,reload);window.removeEventListener('storage',storage);window.removeEventListener('aa-before-route',leave);window.removeEventListener('beforeunload',leave)}
 },[user])
 useEffect(()=>{if(editing&&!rows.some(r=>r.id===editing)){edit('');dirty.current=false}},[rows,editing])
 useEffect(()=>{if(deleting)confirm.current?.showModal();else confirm.current?.close()},[deleting])
 const q=query.trim().toLowerCase(),start=cutoff(period)
 const filtered=rows.filter(r=>(!period||r.date>=start)&&(side==='전체 거래'||side===r.side)&&[r.name,r.code,r.reason,r.basis,r.plan].some(s=>s.toLowerCase().includes(q))).sort((a,b)=>(a.date.localeCompare(b.date)||a.created.localeCompare(b.created))*(sort==='최신순'?-1:1))
 const pages=Math.max(1,Math.ceil(filtered.length/15)),page=Math.min(requested,pages)
 function saved(){dirty.current=false;create(false);edit('');setStatus('투자 기록을 저장했어요.')}
 async function remove(){if(!deleting)return;try{await deleteJournal(deleting);expand('');setStatus('투자 기록을 삭제했어요.')}catch{setStatus('삭제하지 못했어요. 목록을 다시 확인해 주세요.')}setDeleting(undefined)}
 if(user===null)return <main className="investment-notes personal-journal"><h1>투자 노트</h1><div className="in-empty"><h2>로그인하면 투자 노트를 쓸 수 있어요.</h2><p>기록은 계정에 저장돼요.</p><a className="in-primary" href="/login">로그인하기</a></div></main>
 return <main className="investment-notes personal-journal"><header className="jn-between"><div><h1>투자 노트</h1><p>나의 실제 투자 경험과 판단을 기록해 보세요.</p></div><button className="in-primary" disabled={creating||loadError} onClick={()=>{if(close()){expand('');newForm(k=>k+1);create(true);setStatus('')}}}><Plus size={16}/> 투자 기록 작성</button></header>
 <Slide open={creating}><JournalForm key={formKey} close={close} saved={saved} onDirty={v=>dirty.current=v}/></Slide>
 <div className="in-filters"><label className="in-search"><Search size={18}/><input aria-label="투자 기록 검색" placeholder="종목명, 종목 코드 또는 기록 내용 검색" value={query} onChange={e=>changeFilter(()=>setQuery(e.target.value))}/></label><select aria-label="거래 기간" value={period} onChange={e=>changeFilter(()=>setPeriod(+e.target.value))}>{[0,1,3,6].map(m=><option key={m} value={m}>{m?'최근 '+m+'개월':'전체 기간'}</option>)}</select></div>
 <div className="in-tabs">{['전체 거래','매수','매도'].map(s=><button key={s} aria-pressed={s===side} onClick={()=>changeFilter(()=>setSide(s))}>{s}</button>)}<select aria-label="정렬" value={sort} onChange={e=>changeFilter(()=>setSort(e.target.value))}><option>최신순</option><option>오래된순</option></select></div>
 <div className="jn-between"><small>전체 {rows.length}건{rows.length!==filtered.length&&' · 검색 결과 '+filtered.length+'건'}</small><small role="status">{status}</small></div>
 {loadError?<p role="alert">투자 기록을 불러오지 못했어요. 서버 연결을 확인해 주세요.</p>:!filtered.length?<div className="in-empty"><NotebookPen/><p>{rows.length?'조건에 해당하는 기록이 없어요.':'아직 작성한 투자 기록이 없어요. 첫 투자 경험을 기록해 보세요.'}</p></div>:<>
 <div className="in-table"><table><thead><tr>{['거래일','종목명','구분','체결 가격','수량','거래 금액','투자 기록',''].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{filtered.slice((page-1)*15,page*15).map(r=>{
 const open=r.id===expanded,preview=sections.map(s=>r[s.key].trim()).find(Boolean)||'작성된 투자 기록 없음'
 return <Fragment key={r.id}><tr><td>{r.date.replaceAll('-','.')}</td><td><b>{r.name}</b><small>{r.code}</small></td><td data-side={r.side}>{r.side}</td><td>{format(r.price)}원</td><td>{format(r.qty)}주</td><td>{format(r.total)}원</td><td><span className="jn-preview">{preview}</span></td><td><button aria-expanded={open} aria-label={r.name+' 기록 '+(open?'접기':'펼치기')} onClick={()=>{if(close())expand(open?'':r.id)}}><ChevronDown size={17}/></button></td></tr>
 <tr className="jn-detail"><td colSpan={8}><Slide open={open}>{editing===r.id?<JournalForm entry={r} close={close} saved={saved} onDirty={v=>dirty.current=v}/>:<div className="jn-paper"><div className="jn-between"><h3>투자 기록</h3><div><button onClick={()=>{if(close())edit(r.id)}}>수정</button> <button onClick={()=>setDeleting(r)}>삭제</button></div></div>{sections.map(s=><div className="jn-read" key={s.key}><b>{s.title}</b><p>{r[s.key].trim()||'작성된 내용이 없습니다.'}</p></div>)}</div>}</Slide></td></tr></Fragment>})}</tbody></table></div>
 <nav className="in-pages" aria-label="기록 페이지">{Array.from({length:pages},(_,i)=>i+1).filter(n=>n===1||n===pages||Math.abs(page-n)<=2).map(n=><button key={n} aria-current={page===n?'page':undefined} onClick={()=>{if(close()){setPage(n);expand('')}}}>{n}</button>)}</nav></>}
 <dialog ref={confirm} className="in-dialog" onCancel={()=>setDeleting(undefined)}><p>이 투자 기록을 삭제하시겠어요? 삭제한 기록은 복구할 수 없어요.</p><button onClick={()=>setDeleting(undefined)}>취소</button> <button className="in-primary" onClick={remove}>삭제</button></dialog></main>
}

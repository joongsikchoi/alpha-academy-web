import {useEffect,useRef,useState,type ReactNode} from 'react'
import {ChevronDown,X} from 'lucide-react'
import {searchStocks} from '../practice/stocks'
import {useApi} from '../api/hooks'
import {newRef} from '../api/ref'
import {sections,valid,today,format,saveJournal,type JournalEntry,type JournalFields} from './journalStore'

export function Slide({open,children}:{open:boolean;children:ReactNode}){
 const ref=useRef<HTMLDivElement>(null)
 useEffect(()=>{if(ref.current)ref.current.inert=!open},[open])
 return <div ref={ref} className="jn-slide" data-open={open} aria-hidden={!open}><div>{children}</div></div>
}
export function JournalForm({entry,close,saved,onDirty}:{entry?:JournalEntry;close:()=>void;saved:()=>void;onDirty:(value:boolean)=>void}){
 const [id]=useState(()=>entry?.id??newRef()),[version]=useState(entry?.updated)
 const [date,setDate]=useState(entry?.date??today),[code,setCode]=useState(entry?.code??''),[query,setQuery]=useState(entry?.name??''),[searching,search]=useState(false)
 const [side,setSide]=useState<JournalFields['side']>(entry?.side??'매수'),[price,setPrice]=useState(entry?String(entry.price):''),[qty,setQty]=useState(entry?String(entry.qty):'')
 const [texts,setTexts]=useState({reason:entry?.reason??'',basis:entry?.basis??'',plan:entry?.plan??''}),[expanded,expand]=useState(!!entry)
 const [busy,setBusy]=useState(false),saving=useRef(false),[error,setError]=useState('')
 const fields={date,code,side,price:Number(price),qty:Number(qty),...texts}
 const found=useApi(searching&&query.trim()?()=>searchStocks(query):null,[searching,query]),matches=(found.data??[]).slice(0,20)
 async function save(){
  if(!valid(fields)||saving.current)return
  saving.current=true;setBusy(true);setError('')
  try{await saveJournal(fields,id,version);onDirty(false);saved()}
  catch{setError('저장하지 못했어요. 입력 내용과 저장 상태를 확인해 주세요.')}
  finally{saving.current=false;setBusy(false)}
 }
 return <form className="jn-form" onChange={()=>onDirty(true)} onSubmit={e=>{e.preventDefault();void save()}}>
 <div className="jn-between"><h2>{entry?'투자 기록 수정':'새로운 투자 기록'}</h2><button type="button" aria-label="입력 영역 닫기" disabled={busy} onClick={close}><X size={16}/></button></div>
 <fieldset disabled={busy}><div className="jn-fields"><label>거래일<input required type="date" value={date} max={today()} onChange={e=>setDate(e.target.value)}/></label>
 <div className="jn-stock" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))search(false)}}><label>종목명<input required autoComplete="off" value={query} placeholder="종목명 또는 코드" onFocus={()=>search(true)} onKeyDown={e=>{if(e.key==='Escape')search(false);if(e.key==='ArrowDown'){e.preventDefault();e.currentTarget.closest('.jn-stock')?.querySelector('button')?.focus()}}} onChange={e=>{setQuery(e.target.value);setCode('');search(true)}}/></label>
 {searching&&<div className="jn-options">{matches.length?matches.map(s=><button key={s.id} type="button" onClick={()=>{setCode(s.code);setQuery(s.name);search(false);onDirty(true)}}>{s.name} · {s.code}</button>):<span>{!query.trim()?'종목명이나 코드를 입력하세요.':found.loading?'찾는 중이에요.':'검색 결과가 없어요.'}</span>}</div>}</div>
 <label>구분<select value={side} data-side={side} onChange={e=>setSide(e.target.value as typeof side)}><option>매수</option><option>매도</option></select></label>
 <label>체결 가격 (원)<input type="number" min="0" step="any" required value={price} onChange={e=>setPrice(e.target.value)}/></label>
 <label>수량 (주)<input type="number" min="1" step="1" required value={qty} onChange={e=>setQty(e.target.value)}/></label>
 <label>거래 금액<output>{fields.price>0&&Number.isSafeInteger(fields.qty)&&fields.qty>0&&Number.isFinite(fields.price*fields.qty)?format(fields.price*fields.qty)+'원':'—'}</output></label></div>
 <button type="button" className="jn-toggle" aria-expanded={expanded} onClick={()=>expand(!expanded)}>투자 기록 작성 <ChevronDown size={16}/></button>
 <Slide open={expanded}><div className="jn-paper"><h3>나의 투자 노트</h3><p>당시의 투자 판단을 돌아볼 수 있도록 자신의 생각을 기록해 보세요.</p><div className="jn-prompts">{sections.map(s=><label key={s.key}><b>{s.title}</b><small>{s.hint}</small><textarea rows={3} aria-label={s.title} placeholder={s.placeholder} value={texts[s.key]} onChange={e=>setTexts({...texts,[s.key]:e.target.value})}/></label>)}</div><small className="jn-count">총 {Array.from(texts.reason+texts.basis+texts.plan).length}자</small></div></Slide></fieldset>
 {error&&<p role="alert">{error}</p>}<div className="jn-actions"><button type="button" disabled={busy} onClick={close}>취소</button><button className="in-primary" disabled={!valid(fields)||busy}>투자 기록 저장하기</button></div></form>
}

import {useEffect,useRef,useState} from 'react'
import {ArrowLeft,NotebookPen} from 'lucide-react'
import {trade} from '../practice/links'
import {money} from '../practice/links'
import {useBars} from '../practice/stocks'
import {StockChart} from '../sim/Charts'
import {saveInvestmentNote} from '../practice/store'
import type {Execution,InvestmentNote} from '../practice/account'
import {displayDay,displayTime,tradingDay} from './dates'

export function RecordDetail({trade:t,note}:{trade:Execution;note?:InvestmentNote}){
 const [body,setBody]=useState(note?.body??''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false)
 const [target,setTarget]=useState(''),dialog=useRef<HTMLDialogElement>(null),back=useRef<HTMLAnchorElement>(null)
 const dirty=body!==(note?.body??''),allow=useRef(false),bars=useBars(t.code)
 useEffect(()=>{back.current?.focus({preventScroll:true})},[])
 useEffect(()=>{
  if(!dirty)return
  function unload(e:BeforeUnloadEvent){if(!allow.current){e.preventDefault();e.returnValue=''}}
  function change(event:Event){
   if(allow.current)return
   event.preventDefault();const e=(event as CustomEvent<HashChangeEvent>).detail;history.replaceState(history.state,'',e.oldURL);setTarget(e.newURL)
  }
  function click(e:MouseEvent){
   const link=(e.target as Element).closest<HTMLAnchorElement>('a[href]')
   if(!allow.current&&link&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&link.target!=='_blank'&&link.href!==location.href){
    e.preventDefault();e.stopImmediatePropagation();setTarget(link.href)
   }
  }
  window.addEventListener('aa-before-route',change);window.addEventListener('beforeunload',unload)
  document.addEventListener('click',click,true)
  return ()=>{window.removeEventListener('aa-before-route',change);window.removeEventListener('beforeunload',unload);document.removeEventListener('click',click,true)}
 },[dirty])
 useEffect(()=>{if(target)dialog.current?.showModal();else dialog.current?.close()},[target])
 async function save(){
  setBusy(true)
  try{await saveInvestmentNote(t.id,body);if(!body.trim())setBody('');setMessage('매매 회고가 저장되었어요.');return true}
  catch{setMessage('저장하지 못했어요. 입력한 내용을 확인하고 다시 시도해 주세요.');return false}
  finally{setBusy(false)}
 }
 function leave(){allow.current=true;setTarget('');location.assign(target)}
 return <><a ref={back} className="in-back" href={trade}><ArrowLeft size={17}/>보유 자산으로 돌아가기</a>
 <header className="in-detail-head"><div><h1>{t.name??t.code}</h1><p>{t.code} · {displayDay(t.time)} {displayTime(t.time)}</p></div><b data-side={t.side}>{t.side} 기록</b></header>
 <dl className="in-summary">{[['가상 체결 가격',money(t.price)],['거래 수량',t.qty.toLocaleString()+'주'],['총 거래 금액',money(t.total)]].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
 <div className="in-columns"><div>{bars.data?.length?<StockChart history={bars.data} trade={{date:t.fillDate||tradingDay(t.time),price:t.price,side:t.side}}/>:<p role="status">{bars.error?'시세를 불러오지 못했어요.':'불러오는 중이에요.'}</p>}<small>일별 종가 기준 · 체결 가격은 매매 시점의 원형 표시로 확인할 수 있어요.</small>
 <section className="in-original"><h2>당시 투자 메모</h2><p>{t.memo||'매매 당시 작성한 투자 메모가 없습니다.'}</p></section></div>
 <section className="in-editor"><h2><NotebookPen size={20}/> 나의 매매 회고</h2><p>이번 매매를 돌아보며 자유롭게 기록해 보세요.</p>
 <textarea aria-label="나의 매매 회고" value={body} disabled={busy} onChange={e=>{setBody(e.target.value);setMessage('')}} placeholder={'나의 생각과 판단을 자유롭게 작성해 보세요.\n\n당시에는 어떤 점을 고려했나요?\n지금 돌아보면 어떤 점을 새롭게 알게 되었나요?\n앞으로의 투자 판단에 참고하고 싶은 내용을 기록해 보세요.'}/>
 <small>{Array.from(body).length.toLocaleString()}자</small><button className="in-primary" disabled={busy} onClick={save}>회고 저장하기</button>
 <small role="status">{message} {dirty?'저장되지 않은 변경 사항이 있어요.':note?'마지막 저장: '+displayDay(note.updated)+' '+displayTime(note.updated):'아직 작성하지 않은 회고예요.'}</small></section></div>
 <dialog className="in-dialog" ref={dialog} onCancel={()=>setTarget('')} aria-labelledby="in-confirm"><h2 id="in-confirm">저장되지 않은 내용이 있어요.</h2><p>작성한 내용을 저장하고 이동하시겠어요?</p><div><button onClick={()=>setTarget('')}>계속 작성하기</button><button disabled={busy} onClick={leave}>저장하지 않고 이동</button><button className="in-primary" disabled={busy} onClick={async()=>{if(await save())leave();else setTarget('')}}>저장하고 이동</button></div></dialog></>
}

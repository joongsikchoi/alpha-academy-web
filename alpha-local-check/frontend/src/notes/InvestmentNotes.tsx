import {useEffect,useLayoutEffect,useRef,useState,type ReactNode} from 'react'
import {trade as tradingUrl} from '../practice/links'
import {useAccountState,refreshAccount} from '../practice/store'
import type {Account} from '../practice/account'
import {RecordList} from './RecordList'
import {RecordDetail} from './RecordDetail'
import './notes.css'

type Render=(open:(id:string)=>void)=>ReactNode
export function InvestmentNotes({tradeId,children}:{tradeId:string|null;children?:Render}){
 const {status,account}=useAccountState()
 useEffect(()=>{refreshAccount()},[])
 if(!account&&children)return <>{children(()=>{})}</>
 if(!account)return <main className="investment-notes"><h1>매매 회고</h1>{status==='login'?<div className="in-empty"><h2>로그인하면 매매 회고를 쓸 수 있어요.</h2><p>회고는 계정에 저장돼요.</p><a className="in-primary" href="/login">로그인하기</a></div>:<p role="status">{status==='error'?'기록을 불러오지 못했어요.':'불러오는 중이에요.'}</p>}</main>
 return <Notes account={account} tradeId={tradeId}>{children}</Notes>
}
function Notes({account,tradeId,children}:{account:Account;tradeId:string|null;children?:Render}){
 const list=useRef<HTMLDivElement>(null),scroll=useRef(0),opener=useRef('')
 const [shown,setShown]=useState(tradeId),[closing,setClosing]=useState(false)
 const trade=account.trades.find(t=>t.id===shown)
 useLayoutEffect(()=>{
  if(tradeId&&!account.trades.some(t=>t.id===tradeId)){location.replace(tradingUrl);return}
  if(tradeId){setShown(tradeId);setClosing(false);return}
  if(!shown)return
  setClosing(true)
  const timeout=setTimeout(()=>{
   setShown(null);setClosing(false)
   requestAnimationFrame(()=>{
    const item=list.current?.querySelector<HTMLButtonElement>('[data-trade="'+CSS.escape(opener.current)+'"]')??list.current?.querySelector('input')
    item?.focus({preventScroll:true});window.scrollTo(0,scroll.current)
   })
  },matchMedia('(prefers-reduced-motion:reduce)').matches?0:350)
  return ()=>clearTimeout(timeout)
 },[tradeId,shown,account.trades])
 useLayoutEffect(()=>{if(list.current)list.current.inert=!!trade},[trade])
 function open(id:string){if(trade)return;opener.current=id;scroll.current=window.scrollY;location.hash=tradingUrl+'?trade='+encodeURIComponent(id)}
 const Container=children?'div':'main'
 return <Container className={children&&!trade?undefined:"investment-notes"}><div className={'in-stage'+(trade?' in-open':'')}>
 <div ref={list} className="in-list">{children?children(open):<RecordList account={account} open={open}/>}</div>
 {trade&&<article key={trade.id} className={'in-detail'+(closing?' in-closing':'')}><RecordDetail trade={trade} note={account.notes?.[trade.id]}/></article>}</div></Container>
}

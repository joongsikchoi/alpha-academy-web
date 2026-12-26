import {useSyncExternalStore} from 'react'
import type {Account,InvestmentNote} from './account'
import {getAccount,listOrders,listNotes,placeOrder,resetVtAccount,createNote,editNote,deleteNote,cancelOrder} from '../api/me'
import {getStocks} from '../api/content'
import {getTokens,onAuthChange} from '../api/client'
// 가상 계좌·거래·거래별 노트는 서버(로그인 사용자별). 관심 종목은 이 브라우저에만 저장.
const favoritesKey='aa-practice-favorites-v1',event='aa-practice-change'
let cachedFavorites:Record<string,string>={},rawFavorites:string|null|undefined
function read(key:string){try{return localStorage.getItem(key)}catch{return null}}
function save(key:string,value:unknown){localStorage.setItem(key,JSON.stringify(value));window.dispatchEvent(new Event(event))}
function favorites(){
 const raw=read(favoritesKey)
 if(raw!==rawFavorites){cachedFavorites=raw?JSON.parse(raw):{};rawFavorites=raw}
 return cachedFavorites
}
function subscribeLocal(fn:()=>void){window.addEventListener(event,fn);window.addEventListener('storage',fn);return ()=>{window.removeEventListener(event,fn);window.removeEventListener('storage',fn)}}
export const useFavorites=()=>useSyncExternalStore(subscribeLocal,favorites)
async function locked(key:string,fn:()=>void){if(navigator.locks)await navigator.locks.request(key,fn);else fn()}
export function toggleFavorite(code:string){return locked(favoritesKey,()=>{const next={...favorites()};if(next[code])delete next[code];else next[code]=new Date().toISOString();save(favoritesKey,next)})}
export function resetFavorites(){return locked(favoritesKey,()=>save(favoritesKey,{}))}

// ---- 서버 계좌 ----
export type AccountState={status:'login'|'loading'|'error'|'ok';account:Account|null;error?:string}
let state:AccountState={status:getTokens()?'loading':'login',account:null}
let loading:Promise<void>|null=null,loadedFor:string|null|undefined
const subs=new Set<()=>void>()
const emit=()=>subs.forEach(f=>f())
const names=new Map<string,string>()
async function fetchAccount(){
 const [a,orders,notes]=await Promise.all([getAccount(),listOrders(),listNotes()])
 a.holdings.forEach(h=>names.set(h.code,h.name))
 const unknown=[...new Set(orders.map(o=>o.code))].filter(c=>!names.has(c))
 for(let i=0;i<unknown.length;i+=100){(await getStocks({codes:unknown.slice(i,i+100),size:100})).items.forEach(s=>names.set(s.code,s.name))}
 const noteMap:Record<string,InvestmentNote&{serverId:number}>={}
 notes.filter(n=>n.order_id!=null).forEach(n=>{noteMap[String(n.order_id)]={id:String(n.id),serverId:n.id,tradeId:String(n.order_id),body:n.body,created:n.created_at,updated:n.reviewed_at??n.created_at}})
 const account:Account={id:'server',created:a.history[0]?.time??'',cash:a.cash,initial:a.initial_cash,rule:a.rule,
  positions:a.holdings.map(h=>({code:h.code,qty:h.qty,cost:h.avg_price*h.qty,name:h.name,price:h.last_close})),
  trades:orders.filter(o=>o.status!=='cancelled').map(o=>{const price=o.fill?.price??0
   return {id:String(o.id),accountId:'server',code:o.code,name:names.get(o.code),side:o.side==='buy'?'매수':'매도',qty:o.qty,price,quoteTime:o.fill?.trade_date??'',total:price*o.qty,fee:o.fill?.fee??0,realized:0,memo:o.memo??'',time:o.created_at,
    status:o.status==='filled'?'filled':o.status==='rejected'?'rejected':'pending',fillDate:o.fill?.trade_date??o.fill_date,rejectReason:o.reject_reason}}),
  marks:a.history.map(m=>({time:m.time,cash:m.cash,equity:m.total-m.cash,total:m.total,quoteTime:m.date??''})),notes:noteMap}
 return account
}
export function refreshAccount(){
 const key=getTokens()?.refresh_token??null
 loadedFor=key
 if(!key){state={status:'login',account:null};emit();return Promise.resolve()}
 if(!state.account){state={status:'loading',account:null};emit()}
 loading=fetchAccount().then(account=>{if(loadedFor===key){state={status:'ok',account};emit()}})
  .catch(e=>{if(loadedFor===key){const login=e?.status===401;state={status:login?'login':'error',account:null,error:login?undefined:(e?.message||'계좌를 불러오지 못했어요.')};emit()}})
  .finally(()=>{loading=null})
 return loading
}
onAuthChange(()=>{if((getTokens()?.refresh_token??null)!==loadedFor)refreshAccount()})
function subscribe(fn:()=>void){
 subs.add(fn)
 // 처음 보거나 다른 탭에서 로그인·로그아웃했으면 다시 받는다
 if(loadedFor===undefined||(getTokens()?.refresh_token??null)!==loadedFor)refreshAccount()
 const storage=(e:StorageEvent)=>{if(e.key==='alpha.auth')refreshAccount()}
 window.addEventListener('storage',storage)
 return ()=>{subs.delete(fn);window.removeEventListener('storage',storage)}
}
export const useAccountState=()=>useSyncExternalStore(subscribe,()=>state)
export const useAccount=()=>useAccountState().account

/** 주문 접수(가격은 보내지 않는다. 서버가 종가로 체결) */
export async function submitOrder(order:{code:string;side:'매수'|'매도';qty:number;memo:string}){
 const o=await placeOrder(order.code,order.side==='매수'?'buy':'sell',order.qty,order.memo)
 await refreshAccount()
 return o
}
/** 체결 전(대기) 주문 취소. 체결되면(평일 15:50 이후) 취소할 수 없다 */
export async function cancelTrade(id:string){await cancelOrder(Number(id));await refreshAccount()}
export async function resetAccount(){await resetVtAccount();await refreshAccount()}

export async function saveInvestmentNote(tradeId:string,body:string){
 const account=state.account
 const trade=account?.trades.find(t=>t.id===tradeId)
 if(!account||!trade)throw Error('거래 내역을 찾을 수 없어요.')
 const prior=account.notes?.[tradeId] as (InvestmentNote&{serverId?:number})|undefined
 if(body.trim()){if(prior?.serverId)await editNote(prior.serverId,body);else await createNote(body,trade.code,null,Number(tradeId))}
 else if(prior?.serverId)await deleteNote(prior.serverId)
 await refreshAccount()
}

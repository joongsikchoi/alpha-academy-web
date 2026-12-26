// 가상 계좌 모양(팀원 화면 기준). 값은 서버(/me/vt/*)에서 받아 store.ts가 채운다.
// 체결은 서버가 한다: 15:30 전 주문은 그날 종가, 이후는 다음 거래일 종가, 수수료 0.25%.
export const initialCapital=10_000_000
export const feeRate=0.0025
export type Side='매수'|'매도'
export type Position={code:string;qty:number;cost:number;name?:string;price?:number}
export type TradeStatus='pending'|'filled'|'rejected'
export type Execution={id:string;accountId:string;code:string;side:Side;qty:number;price:number;quoteTime:string;total:number;fee:number;realized:number;memo:string;time:string
 status:TradeStatus;fillDate:string;rejectReason:string|null;name?:string}
export type Mark={time:string;cash:number;equity:number;total:number;quoteTime:string}
export type InvestmentNote={id:string;tradeId:string;body:string;created:string;updated:string}
export type Account={notes?:Record<string,InvestmentNote>;id:string;created:string;cash:number;positions:Position[];trades:Execution[];marks:Mark[];initial:number;rule:string}
type Quote=(code:string)=>number
export function valuePortfolio(account:Account,quote:Quote){
 const holdings=account.positions.map(p=>{
  const price=quote(p.code),value=price*p.qty,gain=value-p.cost
  return {...p,price,value,gain,average:p.cost/p.qty,rate:p.cost?gain/p.cost*100:0}
 })
 const equity=holdings.reduce((sum,p)=>sum+p.value,0),total=account.cash+equity,gain=total-account.initial
 return {holdings,equity,total,gain,rate:gain/account.initial*100}
}
/** 접수 전 확인(최근 종가 기준). 최종 판단은 서버가 한다 */
export function orderError(account:Account,order:{qty:number;price:number;side:Side;code:string}){
 if(!Number.isSafeInteger(order.price)&&!(order.price>0))return '체결 가능한 기준가가 없습니다.'
 if(!Number.isSafeInteger(order.qty)||order.qty<=0)return '거래 가능한 정수 수량을 입력해 주세요.'
 if(order.side==='매수'&&order.price*order.qty*(1+feeRate)>account.cash)return '매수 가능 금액을 초과했어요.'
 if(order.side==='매도'&&order.qty>sellable(account,order.code))return '보유 수량을 초과했어요.'
 return ''
}
/** 보유 수량에서 아직 체결 안 된 매도 주문을 뺀 수량 */
export function sellable(account:Account,code:string){
 const held=account.positions.find(p=>p.code===code)?.qty||0
 const pending=account.trades.filter(t=>t.code===code&&t.side==='매도'&&t.status==='pending').reduce((n,t)=>n+t.qty,0)
 return Math.max(0,held-pending)
}

import {useEffect,useRef,useState} from 'react'
import {X,Plus,Minus} from 'lucide-react'
import {quoteFrom,useBars,type Stock} from './stocks'
import {feeRate,orderError,sellable,type Account,type Side} from './account'
import {submitOrder} from './store'
import {money} from './links'
export function TradingDrawer({stock:s,account,onClose,onDone}:{stock:Stock;account:Account;onClose:()=>void;onDone:(message:string)=>void}){
 const ref=useRef<HTMLDialogElement>(null),sending=useRef(false),timer=useRef<number>(),[closing,setClosing]=useState(false)
 type Pending={code:string;side:Side;qty:number;price:number;memo:string}
 const [side,setSide]=useState<Side>('매수'),[input,setInput]=useState(''),[memo,setMemo]=useState(''),[pending,setPending]=useState<Pending|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false)
 const bars=useBars(s.code),q=quoteFrom(s.code,bars.data??[])??{price:0,asOf:''},held=sellable(account,s.code)
 const buying=side==='매수',max=buying&&q.price>0?Math.floor(account.cash/(q.price*(1+feeRate))):held
 const qty=/^\d+$/.test(input)?Number(input):0
 const validation=orderError(account,{side,qty,price:q.price,code:s.code})
 useEffect(()=>{const el=ref.current!;el.showModal();return ()=>{clearTimeout(timer.current);el.close()}},[])
 function close(done?:string){if(closing)return;setClosing(true);timer.current=window.setTimeout(()=>done?onDone(done):onClose(),matchMedia('(prefers-reduced-motion: reduce)').matches?0:260)}
 function review(){if(validation)return;setError('');setPending({code:s.code,side,qty,price:q.price,memo:memo.trim()})}
 async function confirm(){if(!pending||sending.current)return;sending.current=true;setBusy(true)
 try{const o=await submitOrder(pending);close(o.status==='rejected'?s.name+' 주문이 거절되었습니다. '+(o.reject_reason??''):s.name+' '+qty+'주 가상 '+side+' 주문을 접수했어요. '+o.fill_date+' 종가로 연습 체결돼요.')}catch(e){setError(e instanceof Error?e.message:'거래를 저장할 수 없습니다.');setPending(null);setBusy(false);sending.current=false}}
 return <dialog className={'pr-drawer'+(closing?' closing':'')} ref={ref} aria-labelledby="pr-drawer-heading" onCancel={e=>{e.preventDefault();if(!busy){if(pending)setPending(null);else close()}}}>
 <div className="pr-between"><h2 id="pr-drawer-heading">{pending?'가상 거래 확인':'가상 매매'}</h2><button className="pr-icon" aria-label="매매 패널 닫기" disabled={busy} onClick={()=>close()}><X/></button></div>
 <div className="pr-identity"><i>{(s.english||s.name).charAt(0)}</i><div><h3>{s.name}</h3><small>{s.code} · {s.market}</small></div></div>
 {pending?<><p>교육용 가상 거래입니다. 아래 내용을 확인해 주세요.</p><dl>{[['구분',side],['최근 종가',money(pending.price)],['수량',pending.qty+'주'],['예상 거래 금액',money(pending.qty*pending.price)]].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl><div className="pr-confirm"><button disabled={busy} onClick={()=>setPending(null)}>취소</button><button className="primary" autoFocus disabled={busy} onClick={confirm}>가상 {side} 확인</button></div></>:<>
 <div className="pr-modes">{(['매수','매도'] as const).map(mode=><button key={mode} aria-pressed={side===mode} onClick={()=>{setSide(mode);setInput('');setError('')}}>{mode}</button>)}</div>
 <dl><div><dt>최근 종가</dt><dd>{money(q.price)}</dd></div><small>{q.asOf.slice(0,10)} 종가 · 15:30 전 주문은 그날 종가, 이후는 다음 거래일 종가로 체결</small><div><dt>{buying?'매수 가능 금액':'현재 보유 수량'}</dt><dd>{buying?money(account.cash):held+'주'}</dd></div><div><dt>{side} 가능 최대 수량</dt><dd>{max.toLocaleString()}주</dd></div></dl>
 <label htmlFor="pr-qty"><b>거래 수량</b></label><div className="pr-qty"><button aria-label="수량 감소" disabled={qty<=0} onClick={()=>setInput(String(Math.max(0,qty-1)))}><Minus/></button><input id="pr-qty" inputMode="numeric" value={input} placeholder="0" onChange={e=>{setInput(e.target.value);setError('')}}/><span>주</span><button aria-label="수량 증가" disabled={qty>=max} onClick={()=>setInput(String(qty+1))}><Plus/></button></div>
 <div className="pr-percent">{[10,25,50,100].map(n=><button key={n} onClick={()=>setInput(String(Math.floor(max*n/100)))}>{n}%</button>)}</div>
 <div className="pr-estimate"><span>예상 {side} 금액</span><b>{money(Number.isSafeInteger(qty*q.price)?qty*q.price:0)}</b></div><small>교육용 계산에 수수료 0.25%를 적용합니다.</small>
 <label className="pr-memo"><b>투자 메모</b> <small>선택 사항</small><p>이번 매매를 결정한 이유는 무엇인가요?</p><textarea rows={3} value={memo} onChange={e=>setMemo(e.target.value)} placeholder="기업의 성장 가능성, 재무 정보, 페르소나의 분석 등 나의 판단 근거를 기록해 보세요."/></label>
 <p className="pr-error" role="status">{error||(!buying&&!held?'보유 수량이 없어 매도할 수 없습니다.':input&&validation)}</p><button className={'pr-submit '+(buying?'buy':'sell')} disabled={!!validation||!q.price} onClick={review}>{side}하기</button></>}</dialog>
}

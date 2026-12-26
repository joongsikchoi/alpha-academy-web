import {useRef,useState,useEffect} from 'react'
import {Settings,NotebookPen,ArrowRight} from 'lucide-react'
import {useStock,useBars} from './stocks'
import {StockChart} from '../sim/Charts'
import {useAccountState,resetAccount,refreshAccount,cancelTrade} from './store'
import {valuePortfolio,type Account} from './account'
import {explore,trade,drawerLink,stockLink,money,signed,direction} from './links'
import {Fold} from '../sim/Common'
import {AssetSummary,AssetHistoryChart} from './PortfolioCharts'
import {TradingDrawer} from './TradingDrawer'
function ResetDialog({close,done}:{close:()=>void;done:()=>void}){
 const ref=useRef<HTMLDialogElement>(null),[err,setErr]=useState('')
 useEffect(()=>{const el=ref.current!;el.showModal();return ()=>el.close()},[])
 return <dialog className="pr-reset" ref={ref} onCancel={close} aria-labelledby="pr-reset-title"><h2 id="pr-reset-title">가상 투자금을 초기화하시겠어요?</h2><p>현재 보유 종목, 거래 내역, 투자 메모, 연결된 매매 회고 및 자산 변화 기록이 삭제되고 초기 투자금으로 돌아갑니다.</p><div className="pr-confirm"><button autoFocus onClick={close}>취소</button><button className="primary" onClick={async()=>{try{await resetAccount();done()}catch{setErr('초기화할 수 없습니다.')}}}>초기화하기</button></div>{err&&<p role="alert">{err}</p>}</dialog>
}
function CancelButton({id,label}:{id:string;label:string}){
 const [busy,setBusy]=useState(false),[err,setErr]=useState('')
 return <><button className="pr-cancel" disabled={busy} onClick={async()=>{if(!confirm(label+' 주문을 취소할까요? 체결 전(평일 15:50 이전)에만 취소할 수 있어요.'))return;setBusy(true);setErr('');try{await cancelTrade(id)}catch{setErr('이미 체결됐거나 취소할 수 없는 주문이에요.');setBusy(false)}}}>{busy?'취소하는 중…':'주문 취소'}</button>{err&&<small role="alert">{err}</small>}</>
}
function TradeHistory({account,openReview}:{account:Account;openReview?:(id:string)=>void}){
 const [filter,setFilter]=useState('전체'),[limit,setLimit]=useState(8),rows=account.trades.filter(t=>filter==='전체'||filter===t.side)
 return <section><div className="pr-between"><h2>최근 거래 내역</h2><select aria-label="거래 내역 필터" value={filter} onChange={e=>{setFilter(e.target.value);setLimit(8)}}>{['전체','매수','매도'].map(s=><option key={s}>{s}</option>)}</select></div>
 {rows.length?rows.slice(0,limit).map(t=><article className="pr-transaction" key={t.id}><div className="pr-between"><div><span className={'pr-badge '+(t.side==='매수'?'buy':'sell')}>{t.side}</span> <b>{t.name??t.code}</b><small>{new Date(t.time).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})} KST</small></div><div>{t.status==='filled'?<><b>{money(t.total)}</b><small>{t.qty}주 × {money(t.price)} · {t.fillDate} 종가</small></>:t.status==='pending'?<><b>체결 대기</b><small>{t.qty}주 · {t.fillDate} 종가로 체결 예정</small><CancelButton id={t.id} label={(t.name??t.code)+' '+t.qty+'주 가상 '+t.side}/></>:<><b>거절</b><small>{t.qty}주 · {t.rejectReason}</small></>}</div>{t.status==='filled'&&<button className="pr-review" data-trade={t.id} data-written={!!account.notes?.[t.id]?.body.trim()} onClick={()=>openReview?.(t.id)}>{account.notes?.[t.id]?.body.trim()?<>회고 보기 <ArrowRight size={14}/></>:<><NotebookPen size={14}/> 회고 작성</>}</button>}</div>{t.memo&&<Fold label={<span><NotebookPen size={15}/> 투자 메모 보기</span>}><p>{t.memo}</p></Fold>}</article>):<div className="pr-empty"><h3>{account.trades.length?'선택한 유형의 거래가 없어요.':'아직 거래 내역이 없어요.'}</h3><p>가상 매매를 시작하면 이곳에서 기록을 확인할 수 있어요.</p></div>}{rows.length>limit&&<button onClick={()=>setLimit(limit+8)}>거래 더 보기</button>}</section>
}
function HoldingCharts({holdings}:{holdings:readonly {code:string;name?:string}[]}){
 const [pick,setPick]=useState(holdings[0].code),code=holdings.some(h=>h.code===pick)?pick:holdings[0].code,bars=useBars(code)
 return <section><h2>보유 종목 주가 흐름</h2>
 {holdings.length>1&&<div className="pr-tabs" aria-label="차트로 볼 종목">{holdings.map(h=><button key={h.code} aria-pressed={h.code===code} onClick={()=>setPick(h.code)}>{h.name||h.code}</button>)}</div>}
 {bars.data&&bars.data.length>1?<StockChart key={code} practice drawKey={code} history={bars.data}/>:<p className="pr-empty">{bars.loading?'차트를 불러오는 중이에요.':'이 종목은 표시할 주가 기록이 없어요.'}</p>}</section>
}
export function TradingPage({code,openReview}:{code:string|null;openReview?:(id:string)=>void}){
 const {status:loadStatus,account,error}=useAccountState()
 useEffect(()=>{refreshAccount()},[])
 useEffect(()=>{const m=sessionStorage.getItem('pr-trade-done');if(m){sessionStorage.removeItem('pr-trade-done');setStatus(m);toHoldings()}},[])
 const found=useStock(code),stock=found.data?.code===code?found.data:null,[settings,setSettings]=useState(false),[reset,setReset]=useState(false),[status,setStatus]=useState('')
 const close=()=>{location.hash=trade}
 const toHoldings=()=>setTimeout(()=>document.getElementById('pr-holdings')?.scrollIntoView({behavior:'smooth',block:'start'}),300)
 if(!account)return <><header><h1>보유 자산</h1><p>나만의 투자 전략을 실습하고 투자 현황을 확인해 보세요.</p></header>{loadStatus==='login'?<div className="pr-empty"><h3>로그인하면 가상 매매를 이용할 수 있어요.</h3><p>가상 계좌와 거래 기록은 계정에 저장돼요.</p><a className="pr-link" href="/login">로그인하기</a></div>:loadStatus==='error'?<p role="alert">{error}</p>:<p role="status">불러오는 중이에요.</p>}</>
 const {holdings}=valuePortfolio(account,c=>account.positions.find(p=>p.code===c)?.price??0)
 return <><header className="pr-between"><div><h1>보유 자산</h1><p>나만의 투자 전략을 실습하고 투자 현황을 확인해 보세요.</p></div><div className="pr-settings"><button aria-label="가상 투자 설정" aria-expanded={settings} onClick={()=>setSettings(!settings)}><Settings size={18}/></button>{settings&&<button className="pr-reset-menu" onClick={()=>{setReset(true);setSettings(false)}}>가상 투자금 초기화</button>}</div></header>
 {code&&!stock&&!found.loading&&<p role="alert">종목 코드를 찾을 수 없습니다. <a href={trade}>보유 자산으로 돌아가기</a></p>}{status&&<p className="pr-notice" role="status">{status}</p>}
 <AssetSummary initial={account.initial} cash={account.cash} positions={holdings.map(p=>({code:p.code,name:p.name||p.code,value:p.value}))}/>
 <AssetHistoryChart initial={account.initial} points={account.marks.map(m=>({date:m.time,total:m.total}))}/>
 <section><div className="pr-between"><h2>나의 보유 종목 <small>{holdings.length}개</small></h2><a className="pr-link" href={explore}>새로운 종목 탐색</a></div>
 <span id="pr-holdings" style={{scrollMarginTop:90}}/>{holdings.length?<div className="pr-scroll"><table><thead><tr>{['종목명','보유 수량','평균 매수가','현재가','평가금액','평가손익','수익률','거래'].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{holdings.map(p=><tr key={p.code}><td><a href={stockLink(p.code)}><b>{p.name}</b></a><small>{p.code}</small></td><td>{p.qty}주</td><td>{money(p.average)}</td><td>{money(p.price)}</td><td>{money(p.value)}</td><td className={direction(p.gain)}>{signed(p.gain,0)}원</td><td className={direction(p.rate)}>{signed(p.rate)}%</td><td><a className="pr-pill" href={drawerLink(p.code)}>매매</a></td></tr>)}</tbody></table></div>:<div className="pr-empty"><h3>아직 보유하고 있는 종목이 없어요.</h3><p>종목을 탐색하고 첫 번째 가상 매매를 시작해 보세요.</p><a className="pr-link" href={explore}>종목 탐색하기</a></div>}</section>
 {holdings.length>0&&<HoldingCharts holdings={holdings}/>}
 <TradeHistory account={account} openReview={openReview}/><small className="pr-foot">교육용 가상 투자 · {account.rule}</small>
 {stock&&<TradingDrawer key={stock.code} account={account} stock={stock} onClose={close} onDone={msg=>{setStatus(msg);close();toHoldings()}}/>}
 {reset&&<ResetDialog close={()=>setReset(false)} done={()=>{setReset(false);setStatus('가상 투자금을 초기화했습니다.')}}/>}</>
}

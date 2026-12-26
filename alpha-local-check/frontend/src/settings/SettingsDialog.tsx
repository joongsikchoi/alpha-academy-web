import {useEffect,useLayoutEffect,useRef,useState} from 'react'
import {BookOpen,Check,ClipboardList,Database,CircleHelp,Info,X,History,Wallet,Heart} from 'lucide-react'
import logo from '../assets/brand-violet.svg'
import {version} from '../../package.json'
import {getLearningData,learningSummary,courseStatus,examHistory,getAttempt,resetLearning} from '../learning/progress'
import {resetAccount,resetFavorites} from '../practice/store'
import {clearSimulationHistory} from '../sim/data'
import {resetJournal} from '../notes/journalStore'
import {Fold} from '../sim/Common'
import './settings.css'
import {Withdraw} from './Withdraw'
import {SettingsProfile} from '../onboarding/Onboarding'
import {clearProfile,rememberAccess} from '../onboarding/store'

const tabs=[
 ['나의 투자 프로필',ClipboardList],['학습 기록 관리',BookOpen],['데이터 관리',Database],['이용 안내',CircleHelp],['프로그램 정보',Info]
] as const
const faq=[
 ['학습실은 어떻게 이용하나요?','학습 영역과 코스를 선택해 개념을 읽고 완료한 페이지를 저장하세요. 코스 1에서는 개념 퀴즈로 학습한 내용을 확인할 수 있어요.'],
 ['AI 페르소나는 무엇인가요?','여섯 투자자의 투자 철학을 바탕으로 구성한 교육용 캐릭터예요. 투자자 탐구에서 각 관점을 비교할 수 있어요.'],
 ['과거 시뮬레이션은 어떻게 진행하나요?','종목과 과거 시점을 선택하거나 랜덤으로 시작하세요. 당시 자료를 살펴보고 판단과 근거를 제출하면 4주 뒤의 예시 결과를 확인할 수 있어요.'],
 ['가상 매매에 실제 돈이 사용되나요?','실습실에서 제공하는 가상 투자금으로 매수와 매도를 연습해요. 실제 자금이나 주문은 사용하지 않아요.'],
 ['투자 노트는 어떻게 작성하나요?','투자 노트에서 투자 기록 작성을 누르고 실제 거래 정보와 당시의 판단을 입력하세요. 가상 매매 회고는 실습실의 최근 거래 내역에서 작성할 수 있어요.'],
 ['주가와 분석 정보는 실시간인가요?','실시간이 아니에요. 주가는 평일 장 마감 뒤 그날 종가로 갱신되고, 페르소나 분석은 검수를 거쳐 게시돼요. 각 화면에 표시된 데이터 기준일을 확인하세요.']
]
function Learning(){
 const data=getLearningData(),{done,total,lessonDone,lessonTotal}=learningSummary(data),percent=Math.round(lessonDone*100/(lessonTotal||1))
 if(data.historyUnavailable)return <p role="status">학습 기록을 불러오지 못했어요. 브라우저 저장소를 확인해 주세요.</p>
 return <><p>지금까지의 학습 과정과 기록을 확인해 보세요.</p><div className="st-wash"><b>전체 학습 진행률 {percent}%</b><p>코스 {done} / {total}개 완료 · 레슨 {lessonDone} / {lessonTotal}강 완료</p><progress aria-label="전체 학습 진행률" value={lessonDone} max={lessonTotal||1}/></div><h3>단원별 학습 현황</h3>{data.units.map(u=>{
 const n=u.courseIds.filter(id=>data.records.some(r=>r.courseId===id&&r.userId===data.userId&&courseStatus(r)==='completed')).length
 const lessons=data.courses.filter(c=>u.courseIds.includes(c.id)).reduce((sum,c)=>sum+c.pages.length,0)
 const finished=data.records.filter(r=>u.courseIds.includes(r.courseId)).reduce((sum,r)=>sum+(r.completedPages?.length??0),0)
 return <div className="st-unit"  key={u.id}><span>{u.name} {n===u.courseIds.length&&<Check size={15} aria-label="완료"/>}</span><small>코스 {n} / {u.courseIds.length} · 레슨 {finished} / {lessons}</small><progress aria-label={u.name} value={finished} max={lessons}/></div>
 })}<h3>퀴즈 기록</h3><table><thead><tr><th>퀴즈 이름</th><th>최근 응시일</th><th>결과</th></tr></thead><tbody>{data.quizzes.map(q=>{const records=examHistory(q.id),latest=records.at(-1),a=getAttempt(q.id);if(latest)return <tr key={q.id}><td>{q.title}</td><td>{new Date(latest.completedAt).toLocaleDateString('ko-KR')}</td><td>{records.length}회 · 최근 {latest.score}점 · 최고 {Math.max(...records.map(r=>r.score))}점<br/>{records.some(r=>r.passed)?'통과 · '+new Date(records.find(r=>r.passed)!.completedAt).toLocaleDateString('ko-KR'):'미통과'}</td></tr>;return <tr key={q.id}><td>{q.title}</td><td>{a?new Date(a.completedAt??a.startedAt).toLocaleDateString('ko-KR'):'—'}</td><td>{a?.completedAt?a.correct+' / '+a.total:a?'응시 중':'미응시'}</td></tr>})}</tbody></table></>
}

const operations=[
 {name:'학습 기록 초기화',description:'강의 진행 상태 및 퀴즈 기록을 초기화합니다.',Icon:BookOpen,run:resetLearning},
 {name:'과거 시뮬레이션 기록 삭제',description:'이전에 진행했던 시뮬레이션과 관련 판단 기록을 삭제합니다.',Icon:History,run:clearSimulationHistory},
 {name:'가상 투자 초기화',description:'보유 자산, 보유 종목, 거래 내역, 투자 메모 및 연결된 매매 회고를 초기화합니다.',Icon:Wallet,run:resetAccount},
 {name:'투자 노트 초기화',description:'직접 작성한 실제 투자 기록과 투자 노트를 모두 삭제합니다.',Icon:ClipboardList,run:resetJournal},
 {name:'관심 종목 초기화',description:'등록한 모든 관심 종목을 삭제합니다.',Icon:Heart,run:resetFavorites}
]
function DataManagement(){
 const [selected,choose]=useState<number|null>(null),[busy,setBusy]=useState(false),[message,report]=useState('')
 const confirm=useRef<HTMLDialogElement>(null),cancel=useRef<HTMLButtonElement>(null)
 useLayoutEffect(()=>{if(selected!==null){confirm.current?.showModal();cancel.current?.focus()}else confirm.current?.close()},[selected])
 const all=selected===operations.length
 async function reset(){
  if(selected===null||busy)return
  setBusy(true)
  try{rememberAccess();for(const item of all?operations:[operations[selected]])await item.run()
   if(all)clearProfile()
   report('선택한 기록을 초기화했어요.')}
  catch{report('초기화를 마치지 못했어요. 저장소를 확인하고 다시 시도해 주세요.')}
  finally{window.dispatchEvent(new Event('aa-records-reset'));setBusy(false);choose(null)}
 }
 return <><p>서비스 이용 중 저장된 개인 기록을 관리할 수 있습니다.</p>{operations.map(({name,description,Icon},i)=><div className="st-data" key={name}><Icon size={20}/><div><b>{name}</b><p>{description}</p></div><button aria-label={name} onClick={()=>choose(i)}>초기화</button></div>)}<h3>전체 이용 기록 초기화</h3><p>저장된 모든 학습 및 투자 관련 개인 기록을 초기화합니다.</p><button className="st-danger" onClick={()=>choose(operations.length)}>전체 이용 기록 초기화</button><p role="status">{message}</p><Withdraw/>
 <dialog className="st-confirm" ref={confirm} aria-labelledby="st-warning" onCancel={e=>{e.preventDefault();if(!busy)choose(null)}}><h3 id="st-warning">{all?'전체 이용 기록 초기화':operations[selected??0]?.name}</h3><p>{all?operations.map(o=>o.description).join(' ')+' 투자 프로필과 학습 접근 권한도 초기화합니다.':operations[selected??0]?.description}</p><p>초기화한 기록은 복구할 수 없어요.</p><button ref={cancel} disabled={busy} onClick={()=>choose(null)}>취소</button> <button className="st-danger" disabled={busy} onClick={reset}>초기화하기</button></dialog></>
}
export function SettingsDialog({close}:{close:()=>void}){
 const ref=useRef<HTMLDialogElement>(null),panel=useRef<HTMLDivElement>(null),[tab,setTab]=useState(0),[closing,setClosing]=useState(false)
 useLayoutEffect(()=>{const el=ref.current!,previous=document.body.style.overflow
  el.showModal();document.body.style.overflow='hidden'
  return ()=>{el.close();document.body.style.overflow=previous}
 },[])
 useEffect(()=>{if(closing){const id=setTimeout(close,matchMedia('(prefers-reduced-motion:reduce)').matches?0:200);return ()=>clearTimeout(id)}},[closing,close])
 function dismiss(){if(!ref.current?.querySelector('dialog[open]'))setClosing(true)}
 return <dialog ref={ref} aria-labelledby="settings-title" className={'st-modal'+(closing?' st-closing':'')} onKeyDown={e=>e.stopPropagation()} onCancel={e=>{e.preventDefault();if(e.target===e.currentTarget)dismiss()}} onClick={e=>{if(e.target===e.currentTarget){const r=e.currentTarget.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dismiss()}}}>
 <div className="st-head"><h2 id="settings-title">설정</h2><button aria-label="설정 닫기" onClick={dismiss}><X size={21}/></button></div>
 <div className="st-layout"><aside aria-label="설정 메뉴">{tabs.map(([name,Icon],i)=><button key={name} aria-current={tab===i?'true':undefined} onClick={()=>{setTab(i);panel.current?.scrollTo(0,0)}}><Icon size={18}/>{name}</button>)}</aside>
 <div className="st-panel" ref={panel}><h2>{tabs[tab][0]}</h2>
 {tab===0&&<SettingsProfile/>}
 {tab===1&&<Learning/>}
 {tab===2&&<DataManagement/>}
 {tab===3&&<><p>알파 아카데미 이용에 필요한 정보를 확인해 보세요.</p>{faq.map(([q,a])=><Fold key={q} label={q}>{a}</Fold>)}</>}
 {tab===4&&<><div className="st-about"><img src={logo} alt=""/><b>ALPHA ACADEMY</b><strong>알파 아카데미</strong><small>버전 {version}</small><p>다양한 투자 철학을 배우고, 나만의 투자 기준을 만들어가는 공간.</p></div><h3>프로젝트 소개</h3><p>알파 아카데미는 주식 입문자가 다양한 투자자의 철학과 분석 방법을 학습하고, 직접 투자 판단을 연습할 수 있도록 제작된 AI 기반 주식 교육 플랫폼입니다.</p><h3>개발 정보</h3><dl>{[['프로젝트','가천대학교 P-프로젝트'],['개발팀','ALPHA TEAM'],['서비스명','Alpha Academy'],['서비스 목적','AI 기반 주식 투자 교육']].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
 <h3>서비스 이용 안내 및 유의사항</h3>
 <p>알파 아카데미는 사용자가 다양한 투자 철학과 판단 기준을 학습하고, 자신만의 투자 원칙을 형성할 수 있도록 설계된 교육용 프로그램입니다.</p>
 <p>본 프로그램의 AI 페르소나는 실제 투자자의 공개된 투자 철학과 전략을 바탕으로 교육적 목적에 맞게 재구성한 가상의 모델이며, 해당 인물의 실제 견해나 투자 판단을 대변하지 않습니다. 또한 해당 인물 및 소속 기관과 공식적인 관련이 없습니다.</p>
 <p>본 프로그램에서 제공하는 모든 정보와 분석은 교육 및 학습을 목적으로 하며, 특정 금융상품에 대한 투자 권유, 매수·매도 추천 또는 수익률 보장을 의미하지 않습니다. 실제 투자에 대한 판단과 책임은 투자자 본인에게 있습니다.</p><p><a href="/terms" target="_blank">이용약관</a> · <a href="/privacy" target="_blank">개인정보처리방침</a></p></>}
 </div></div></dialog>
}

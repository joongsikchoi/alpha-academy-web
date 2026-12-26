import {PersonalJournal} from './notes/PersonalJournal'
/// <reference types="vite/client" />
import heroImage from './assets/personas-hero.webp'
import React,{useEffect,useRef,useState,type ReactNode} from 'react'
import {createRoot} from 'react-dom/client'
import {BookOpen,RotateCcw,X} from 'lucide-react'
import {groups,quiz} from './data'
import {Navigation,MenuLinks,href,readRoute} from './Navigation'
import {DailyBriefing} from './Briefing'
import {PracticeLayout} from './practice/PracticeLayout'
import {HistoricalSimulationPage} from './sim/HistoricalSimulationPage'
import {MarketBriefingPage} from './market/MarketBriefingPage'
import {WeeklyDebate} from './WeeklyDebate'
import {HeroPattern} from './HeroPattern'
import {getLearningData,learningSummary,activityHref,learningKey,learningChanged} from './learning/progress'
import './style.css'
import {InvestorExplorePage} from './explore/InvestorExplorePage'
import {LearningRoomPage} from './learning/LearningRoomPage'

const key='alpha-home-demo-v1'
const notice='투자 권유가 아닌 교육·정보 제공 서비스'
const routes:Record<string,string>={'기업·시장 분석 트랙':'과거 시점의 공개 자료로 먼저 판단한 뒤, 운용사의 보유 변화와 비교해요.','규칙 기반 트랙':'과거 데이터에서 추세추종과 가치·모멘텀 규칙이 어떤 신호를 냈는지 살펴봐요.','페르소나 관점 차트':'1·3·5년 차트에서 여섯 투자자의 판단 기준을 비교해요.','내 바구니':'종목별 비중과 업종 쏠림을 살펴봐요.','가상 매매':'당일 종가를 기준으로 연습 체결해요. 실제 주문은 발생하지 않아요.'}
function loadProgress(){
 try{const s=JSON.parse(localStorage.getItem(key)||'null')
 if(s&&Number.isInteger(s.review)&&s.review>=0&&s.review<=quiz.length)return {...s,review:Number(s.review)}
 }catch{}
 return {review:0}
}
type View={kind:'group'|'route'|'review',name?:string,index?:number}
function Modal({title,close,children}:{title:string,close:()=>void,children:ReactNode}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const el=ref.current!;el.showModal();return ()=>el.close()},[])
 return <dialog ref={ref} onCancel={close} onClick={e=>{if(e.target===ref.current)close()}} aria-labelledby="dialog-title"><div className="sheet"><button className="x" aria-label="닫기" onClick={close}><X/></button><small>알파 아카데미 · 가상 예시 데이터</small><h2 id="dialog-title">{title}</h2>{children}<footer>{notice}</footer></div></dialog>
}
function HeroArt(){
 return <div className="heroArt"><img src={heroImage} width={1672} height={941} alt="워런 버핏, 레이 달리오, 캐시 우드, 마이클 버리, 리처드 데니스, 클리프 애스니스"/></div>
}
import {OnboardingGate} from './onboarding/Onboarding'
import {read as readProfile} from './onboarding/store'
import {learningHref} from './learning/path'
function App({settings}:{settings:boolean}){
 const [progress,setProgress]=useState(loadProgress),[view,setView]=useState<View|null>(null),[choice,setChoice]=useState<number|null>(null),[saved,setSaved]=useState(true)
 const [,refreshSettingsData]=useState(0)
 useEffect(()=>{
  const refresh=()=>{setProgress(loadProgress());refreshSettingsData(n=>n+1)}
  window.addEventListener('aa-records-reset',refresh)
  const updateLearning=()=>refreshSettingsData(n=>n+1)
  window.addEventListener(learningChanged,updateLearning)
  const sync=(e:StorageEvent)=>{if(e.key===null||e.key?.startsWith(learningKey))updateLearning();else if(e.key==='aa-learning-cleared'||e.key==='alpha-sim-runs-v1')refresh()}
  window.addEventListener('storage',sync)
  return ()=>{window.removeEventListener(learningChanged,updateLearning);window.removeEventListener('aa-records-reset',refresh);window.removeEventListener('storage',sync)}
 },[])
 const learning=getLearningData()
 const profile=readProfile().profile!
 const summary=learningSummary(learning,profile.courses)
 const {done,total,resume,review:reviewTarget,resumeCourse,reviewCourse}=summary
 const freeStart=profile.free&&!summary.hasRecord,allDone=done===total&&total>0
 const {lessonDone,lessonTotal}=summary
 const percent=lessonTotal===0?0:lessonDone===lessonTotal?100:Math.min(99,Math.round(lessonDone/lessonTotal*100))
 const {review}=progress,question=quiz[review]
 const unitName=(id?:string)=>learning.units.find(u=>u.id===id)?.name
 useEffect(()=>{try{localStorage.setItem(key,JSON.stringify(progress));setSaved(true)}catch{setSaved(false)}},[progress])
 function open(v:View){setView(v);setChoice(null)}
 const routeSnapshot=()=>({...readRoute(),query:location.hash.split('?')[1]})
 const [page,setPage]=useState(routeSnapshot)
 useEffect(()=>{
  const change=(event:HashChangeEvent)=>{
   const guard=new CustomEvent('aa-before-route',{cancelable:true,detail:event})
   if(!window.dispatchEvent(guard))return
   setPage(routeSnapshot());setView(null)
   const path=(url:string)=>new URL(url).hash.split('?')[0]
   const sameRoom=path(event.oldURL)===href('학습실')&&path(event.newURL)===href('학습실')
   const investorPath=href('투자자 탐구')
   const sameInvestorPage=path(event.oldURL).startsWith(investorPath)&&path(event.newURL).startsWith(investorPath)
   const list=(url:string)=>path(url)===href('시장 브리핑')&&!new URLSearchParams(new URL(url).hash.split('?')[1]).has('news')
   if(!sameRoom&&!sameInvestorPage&&!(list(event.oldURL)&&list(event.newURL)))window.scrollTo(0,0)
  }
  window.addEventListener('hashchange',change)
  return ()=>window.removeEventListener('hashchange',change)
 },[])
 const pageView:View|null=(page.group&&page.group!=='투자자 탐구'?(page.name?{kind:'route',name:page.name}:{kind:'group',name:page.group}):null)
 const selection=new URLSearchParams(page.query)
 const briefingSection=<DailyBriefing/>
 function content(current:View|null):{title:string,body:ReactNode}{
 let title='',body:ReactNode=null
 if(current)switch(current.kind){
 case 'group':title=current.name!;body=<><p>이 메뉴에서 연결되는 화면이에요.</p><div className="menuList"><MenuLinks group={title}/></div></>;break
 case 'route':title=current.name!;
 if(title==='복습 및 문제 풀이'){body=<><p>복습할 문제가 {2-review}개예요.</p><button className="primary" onClick={()=>open({kind:'review'})}>복습 열기</button></>;break}
 body=<><small>연결 경로 · {Object.keys(groups).find(k=>groups[k].includes(title))} / {title}</small><p>{routes[title]||'홈에서 이 화면으로 이동하는 경로를 확인할 수 있어요.'}</p>{title==='학습 기록 관리'&&<p>완료한 강의 {done}개 · 완료한 복습 {review}개</p>}{title==='프로그램 정보'&&<p>알파 아카데미는 과거의 국내 주식 자료와 여섯 투자자의 관점을 비교하는 교육용 앱이에요.</p>}<p className="quiet">이 데모에서는 홈과의 연결 위치까지 살펴볼 수 있어요.</p></>;break
 case 'review':title=question?'오늘의 복습':'오늘 복습을 마쳤어요';body=question?<><small>{review+1} / 2문항 · {question.concept}</small><h3>{question.question}</h3><div className="menuList">{question.options.map((s,i)=><button key={s} aria-pressed={choice===i} disabled={choice===question.answer} onClick={()=>setChoice(i)}>{s}</button>)}</div><div aria-live="polite">{choice!==null&&(choice===question.answer?<><p>맞았어요. {question.why}</p><button className="primary" onClick={()=>{setProgress({...progress,review:review+1});setChoice(null)}}>{review===0?'다음 문제':'복습 마치기'}</button></>:<p>다시 생각해 봐요. {question.why}</p>)}</div></>:<p>두 개념을 모두 확인했어요. 홈에 복습 결과를 반영했어요.</p>;break
 }
 return {title,body}
 }
 const {title,body}=content(pageView),modal=content(view)
 return <div className="app">
 <Navigation active={page.group} initialSettings={settings}/>
 {page.group==='실습실'?(page.name==='투자 노트'?<PersonalJournal/>:page.name==='과거 시뮬레이션'?<HistoricalSimulationPage/>:<PracticeLayout name={page.name}/>):page.group==='시장 브리핑'?<MarketBriefingPage name={page.name}/>:page.group==='투자자 탐구'?<InvestorExplorePage name={page.name}/>:page.group==='학습실'&&!page.name?<LearningRoomPage data={learning} unitId={selection.get('unit')}/>:page.group?<main className="destination"><aside aria-label={page.group+' 세부 메뉴'}><b>{page.group}</b><MenuLinks group={page.group} active={page.name}/></aside><section className="card sheet"><small>{page.group} · 가상 예시 데이터</small><h1>{title}</h1>{body}</section></main>:<main>
 <section className="hero"><div><small className="sample">AI 페르소나 기반 주식 교육 플랫폼</small><h1>과거에서 배우고,<br/>나만의 투자 기준을 세워요.</h1><p>{'6명의 AI 페르소나와 함께 다양한 투자 철학을 배우고,\n과거 투자 사례를 통해 나만의 판단 기준을 만들어 보세요.\n'}</p><a className="primary" href={href('투자자 탐구')}>6명의 투자자 만나보기 →</a></div><HeroArt/><HeroPattern/></section>
 <div className="first"><section className="card learning"><div className="cap"><BookOpen/> {learning.historyUnavailable?'학습 기록':allDone?'학습 완료':summary.hasRecord?'학습 재개':'학습 시작'}</div>
 {learning.historyUnavailable?<p role="status">학습 기록을 불러오지 못했어요. 브라우저 저장소를 확인해 주세요.</p>:<>
 <div className="learnbody"><div>{!freeStart&&!allDone&&resumeCourse&&<small>{unitName(resumeCourse.unitId)} · 코스 {resumeCourse.number}</small>}
 <h2>{allDone?'모든 코스를 완료했어요.':freeStart?'원하는 코스에서 학습을 시작해 보세요.':resumeCourse?.title}</h2>
 <p>{allDone?'학습실에서 배운 내용을 다시 살펴보세요.':freeStart?'자신에게 필요한 투자 지식을 자유롭게 학습할 수 있습니다.':summary.hasRecord?(summary.last?'마지막 학습 · '+summary.last.title:'마지막으로 학습한 코스입니다.'):'투자의 기본 개념부터 차근차근 배워보세요.'}</p></div></div>
 <div className="progress"><small>전체 {lessonTotal}강 중 {lessonDone}강 완료</small><b>{percent}%</b><progress aria-label="학습 진행률" value={percent} max={100}/></div>
 {(freeStart||allDone)?<a className="primary" href={learningHref(learning.units[0].id)}>학습실로 이동</a>:resume&&<a className="primary" href={activityHref(resume)}>{summary.hasRecord?'이어서 학습하기':'학습 시작하기'}</a>}</>}</section>
 <section className="card review"><div className="cap"><RotateCcw/> 오늘의 복습</div><h2>최근 완료한 코스</h2>
 <div className="reviewQuestion"><p>{learning.historyUnavailable?'학습 기록을 불러오지 못했어요.':reviewCourse?.title??'아직 완료한 코스가 없어요.'}</p>
 {!learning.historyUnavailable&&<small>{reviewCourse?<>학습 영역 <b>{unitName(reviewCourse.unitId)}</b></>:'코스를 완료하면 복습할 수 있습니다.'}</small>}</div>
 {reviewTarget?<a className="primary" href={activityHref(reviewTarget)}>복습 시작</a>:<button className="primary" disabled>복습 시작</button>}</section></div>
 {briefingSection}
 <WeeklyDebate/></main>}
 <footer className="commonFooter">{notice}{!saved&&<span> · 현재 창에서만 진도가 유지돼요</span>}<nav className="footerLinks" aria-label="약관"><a href="/terms">이용약관</a><a href="/privacy"><b>개인정보처리방침</b></a></nav></footer>
 {view&&<Modal title={modal.title} close={()=>setView(null)}>{modal.body}</Modal>}</div>
}
createRoot(document.getElementById('root')!).render(<OnboardingGate>{settings=><App settings={settings}/>}</OnboardingGate>)

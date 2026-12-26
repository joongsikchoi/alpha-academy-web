import {learningDemo} from './mockData'
import {useEffect,useLayoutEffect,useRef,useState} from 'react'
import {ArrowLeft,Check,CheckCircle2,Menu,List,LockKeyhole,ChevronRight,ArrowRight,X,BookOpen,Play,Lightbulb} from 'lucide-react'
import type {Block} from './lessonContent'
import type {Course,LearningRecord,Quiz,Unit} from './mockData'
import {courseHref,learningHref,quizHref} from './path'
import {availableLessons,recordLesson,saveReaderScroll} from './progress'
import {BookText} from './BookText'
import './course.css'
export const num=(n:number)=>String(n).padStart(2,'0')
export function ContentBlocks({blocks,reader=false}:{blocks:Block[];reader?:boolean}){
 return <div className="lcBlocks">{blocks.map((b,i)=>{
 switch(b.type){
 case 'markdown':return <BookText key={i} text={b.text}/>
 case 'purpose':return reader?<p key={i}>{b.text}</p>:<section className="lcPurpose" key={i}><h3><Lightbulb size={20}/>왜 알아야 할까요?</h3><p>{b.text}</p></section>
 case 'heading':return <h3 key={i}>{b.text}</h3>
 case 'text':return <p key={i}>{b.text}</p>
 case 'emphasis':return <strong key={i}>{b.text}</strong>
 case 'caution':return <aside key={i} className="lcCaution"><b>주의 사항</b><p>{b.text}</p></aside>
 case 'list':{const Tag=b.numbered?'ol':'ul';return <Tag key={i}>{b.items.map((s,j)=><li key={j}>{s}</li>)}</Tag>}
 case 'image':return <figure key={i}><img src={b.url} alt={b.alt} loading="lazy"/>{b.caption&&<figcaption>{b.caption}</figcaption>}</figure>
 case 'formula':return <section key={i}><h3>핵심 공식</h3><div className="lcFormula">{b.expression}</div><p>{b.terms}</p>{b.example&&<p>{b.example}</p>}</section>
 case 'table':return <div key={i} className="lcTable"><table><thead><tr>{b.headers.map((s,j)=><th key={j}>{s}</th>)}</tr></thead><tbody>{b.rows.map((row,j)=><tr key={j}>{row.map((s,k)=><td key={k}>{s}</td>)}</tr>)}</tbody></table></div>
 case 'bars':return <figure className="lcBars" key={i}><figcaption>{b.caption}</figcaption>{b.items.map(item=><div key={item.label}><span>{item.label}</span><i style={{width:Math.abs(item.value)/Math.max(1,...b.items.map(v=>Math.abs(v.value)))*100+'%'}}/><b>{item.value}{b.unit}</b></div>)}</figure>
 case 'diagram':return <ol className="lcDiagram" key={i}>{b.steps.map((s,j)=><li key={j}>{s}</li>)}</ol>
 case 'link':return <a key={i} href={b.url} target="_blank" rel="noreferrer">{b.label} ↗</a>
 }
 })}</div>
}
export function CourseScreen({course:c,unit,record,quiz,params}:{course:Course;unit:Unit;record?:LearningRecord;quiz:Quiz;params:URLSearchParams}){
 const ids=record?.completedPages??[], total=c.pages.length,done=c.pages.filter(p=>ids.includes(p.id)).length
 const available=availableLessons(c,record),frontier=c.pages.find(p=>!ids.includes(p.id))??c.pages[0]
 const requested=params.get('position')??record?.lastPosition
 const target=c.pages.find(p=>p.id===requested||'section-'+p.number===requested)
 const page=target&&available.has(target.id)?target:frontier
 const finished=params.has('finished')&&done===total
 const title=finished?'코스 학습 완료':page.id+'. '+page.title
 const [open,setOpen]=useState(false),[message,report]=useState('')
 const scroller=useRef<HTMLDivElement>(null),body=useRef<HTMLDivElement>(null),menu=useRef<HTMLButtonElement>(null)
 const busy=useRef(false),reset=useRef(false)
 const finalAttempt=params.get('finalAttempt')
 const returnFinal=finalAttempt?'&fromExam=1&finalAttempt='+encodeURIComponent(finalAttempt):''
 const route=courseHref(c,page.id)+returnFinal
 useLayoutEffect(()=>{
  if((requested&&target?.id!==page.id)||(params.has('finished')&&!finished)){
   location.replace(route+(finalAttempt?'&restricted=1':''))
  }
 },[requested,page.id,finished,route])
 useLayoutEffect(()=>{
  const el=scroller.current!,content=body.current!
  setOpen(false);report('')
  const activity=params.get('activity')
  const startAtTop=activity==='start'||activity==='review'
  const top=!reset.current&&!finished&&!startAtTop&&record?.lastPosition===page.id?record.scrollTop??0:0
  if(startAtTop)history.replaceState(history.state,'',route)
  reset.current=false
  let restoring=true,timer=0,last=top
  const restore=()=>{if(restoring)el.scrollTop=top}
  restore()
  const observer=new ResizeObserver(restore);observer.observe(content)
  let alive=true
  const settled=Promise.all([document.fonts.ready,...Array.from(content.querySelectorAll('img'),img=>img.decode().catch(()=>{}))])
  void settled.then(()=>{if(alive){restore();restoring=false;observer.disconnect()}})
  const fail=()=>{if(alive)report('학습 위치를 저장하지 못했어요. 다시 시도해 주세요.')}
  if(!finished)void recordLesson(c,page.id,false,page.id,top).catch(fail)
  function flush(){clearTimeout(timer);if(!finished&&last!==el.scrollTop&&!busy.current){last=el.scrollTop;void saveReaderScroll(c.id,page.id,last).catch(fail)}}
  function scroll(){if(restoring)return;clearTimeout(timer);timer=window.setTimeout(flush,180)}
  const interrupt=()=>{restoring=false;observer.disconnect()}
  el.addEventListener('wheel',interrupt);el.addEventListener('touchstart',interrupt)
  el.addEventListener('scroll',scroll);window.addEventListener('pagehide',flush)
  return ()=>{alive=false;observer.disconnect();clearTimeout(timer);el.removeEventListener('scroll',scroll);el.removeEventListener('wheel',interrupt);el.removeEventListener('touchstart',interrupt);window.removeEventListener('pagehide',flush)}
 },[c,page.id,finished])
 function close(){setOpen(false);menu.current?.focus()}
 useEffect(()=>{if(!open)return;const esc=(e:KeyboardEvent)=>{if(e.key==='Escape')close()};window.addEventListener('keydown',esc);return ()=>window.removeEventListener('keydown',esc)},[open])
 async function move(id:string,complete=false,end=false){
  if(busy.current)return
  busy.current=true
  try{
   await recordLesson(c,page.id,complete,id)
   reset.current=true;setOpen(false);location.hash=courseHref(c,id,end)+returnFinal
   scroller.current?.scrollTo(0,0)
  }catch{report('학습 기록을 저장하지 못했어요. 다시 시도해 주세요.')}
  finally{busy.current=false}
 }
 async function exit(){
  try{if(!finished)await saveReaderScroll(c.id,page.id,scroller.current?.scrollTop??0);location.hash=learningHref(unit.id)}
  catch{report('학습 위치를 저장하지 못했어요. 다시 시도해 주세요.')}
 }
 function next(){
  const remaining=c.pages.find(p=>p.id!==page.id&&!ids.includes(p.id))
  const last=page.number===total
  void move(last?(remaining?.id??page.id):c.pages[page.number].id,true,last&&!remaining)
 }
 return <main className="learningRoom reader">
 <header className="readerHeader"><button ref={menu} aria-label="학습 목차" aria-expanded={open} aria-controls="reader-toc" onClick={()=>setOpen(!open)}><Menu/></button>
 <div><small><BookOpen size={15}/>{c.title}</small><strong>{title}</strong></div>
 <button aria-label="학습실로 돌아가기" onClick={exit}><X/></button></header>
 <div className="readerPosition" role="progressbar" aria-label="현재 읽기 위치" aria-valuenow={finished?total:page.number} aria-valuemax={total}><i style={{width:(finished?100:page.number/total*100)+'%'}}/></div>
 <aside id="reader-toc" className="readerToc" aria-hidden={!open} ref={node=>{if(node)node.inert=!open}} data-open={open}>
 <div className="readerTocTitle"><List size={20}/>학습 목차<button aria-label="목차 닫기" onClick={close}><X/></button></div>
 <header><small>COURSE {num(c.number)}</small><h2>{c.title}</h2><div>학습 진행률 {Math.round(done/total*100)}% <span>{done} / {total}개 완료</span></div><progress value={done} max={total}/></header>
 <nav aria-label="소단원">{c.pages.map(p=>{const allowed=available.has(p.id),Icon=ids.includes(p.id)?CheckCircle2:allowed?Play:LockKeyhole
 return <button key={p.id} aria-disabled={!allowed} title={allowed?undefined:'이전 소단원을 먼저 학습해 주세요.'} aria-current={!finished&&p.id===page.id?'page':undefined} onClick={()=>allowed?(p.id===page.id&&!finished?close():void move(p.id)):report('이전 소단원을 먼저 학습해 주세요.')}><Icon size={16}/>{p.id}. {p.title}{!finished&&p.id===page.id&&<ChevronRight size={15}/>}</button>})}</nav>
 <small className="readerLegend"><CheckCircle2/>완료 <Play/>학습 가능 <LockKeyhole/>미개방</small></aside>
 <div ref={scroller} className="readerScroll"><div ref={body} className={finished?'readerDone':'readerBody'}>
 {finalAttempt&&<p>{params.has('restricted')&&'요청한 소단원이 잠겨 있어요. 이전 소단원부터 학습해 주세요. '}<a href={quizHref(learningDemo.quizzes.find(q=>q.type==='final')!)+'&finalAttempt='+encodeURIComponent(finalAttempt)}>시험 결과로 돌아가기</a></p>}
 {finished?<><span className="readerCheck"><Check size={32}/></span><small>COURSE {num(c.number)}</small><h1>코스 학습을 완료했어요!</h1><strong>{c.title}</strong><p>모든 소단원의 학습을 마쳤어요.</p><div className="readerResult"><b>학습한 소단원 {done} / {total}</b><span>학습 완료율 100%</span><progress value={done} max={total}/></div>
 <h2>이제 배운 내용을 확인해 볼까요?</h2><p>코스 시험을 통해 학습한 내용을 점검해 보세요.</p><p>시험 문항 {quiz.exam?.sets[0].questions.length}문항 · 합격 기준 {quiz.exam?.passScore}점 이상</p><a className="primary" href={quizHref(quiz)}>코스 시험 응시하기</a><div className="readerAux"><button className="secondary" onClick={()=>move(c.pages[0].id)}>다시 복습하기</button><button className="secondary" onClick={exit}>학습실로 돌아가기</button></div></>:
 <><h1>{title}</h1>{page.published?<><ContentBlocks reader blocks={page.blocks}/></>:<p>학습 콘텐츠를 준비하고 있어요.</p>}
 {!finalAttempt&&params.get('fromExam')==='1'&&<p><a href={quizHref(learningDemo.quizzes.find(q=>q.courseId===params.get('examCourse')&&q.type==='practice')??quiz)}>시험 결과로 돌아가기</a></p>}
 <footer>{page.number>1&&<button className="secondary" onClick={()=>move(c.pages[page.number-2].id)}><ArrowLeft size={17}/>이전</button>}<button className="primary" disabled={!page.published} onClick={next}>{page.number===total?<>학습 완료<Check size={17}/></>:<>다음<ArrowRight size={17}/></>}</button></footer></>}
 <p role="status">{message}</p></div></div></main>
}

import {useLayoutEffect,useRef,useState} from 'react'
import {ArrowLeft,ArrowRight,BookOpen,Trophy,Check,Lightbulb,X} from 'lucide-react'
import {examHistory} from '../progress'
import {learningDemo,type LearningData,type Course} from '../mockData'
import {courseHref,learningHref} from '../path'
import {pairAnswers,type Answer,type Exam,type Item,type Result} from './model'
import {accepts} from './grading'
import {PromptText,CaseText,Statements,splitPrompt} from './Controls'
import {QuestionMaterial} from './ImageViewer'
import './results.css'

function Lessons({course,ids,finalAttempt}:{finalAttempt?:string;course?:Course;ids:string[]}){
 return <div className="resultLessons">{ids.map(id=>{
  const owner=learningDemo.courses.find(c=>c.pages.some(p=>p.id===id)),p=owner?.pages.find(p=>p.id===id)
  if(!p||!owner||(!course&&!finalAttempt))return null
  const info=<><i><BookOpen size={18}/></i><span><small>LESSON {p.id}</small><strong>{p.title}</strong></span></>
  return p.published?<a key={p.id} href={courseHref(owner,p.id)+'&fromExam=1'+(finalAttempt?'&finalAttempt='+encodeURIComponent(finalAttempt):!course||owner.id===course.id?'':'&examCourse='+encodeURIComponent(course.id))}>{info}<b>복습하기 <ArrowRight size={15}/></b></a>:
   <div key={p.id}>{info}<small>콘텐츠 준비 중</small></div>
 })}</div>
}
type Submission={value?:Answer;recorded:boolean;correct:boolean}
function AnswerCard({label,value,number,correct=true,recorded=true}:{label:string;value?:string;number?:number;correct?:boolean;recorded?:boolean}){
 const answered=recorded&&!!value?.trim()
 const Icon=correct?Check:X
 return <section className="reviewCard" data-state={answered?(correct?'정답':'오답'):''}>
  <h3>{label}</h3>
  <div>
   {answered&&!!number&&<b>{number}</b>}
   <strong>{!recorded?'제출 답안 기록 없음':answered?value:'미응답'}</strong>
   {answered&&<Icon size={18} aria-label={correct?'정답':'오답'}/>}
  </div>
 </section>
}
function PartAnswers({q,submission}:{q:Item;submission:Submission}){
 const values=pairAnswers(submission.value)

 if(q.type==='match')return <dl className="partAnswers">{q.pairs?.map((pair,i)=><div key={pair.label}>
  <dt>({i+1}) {pair.label}</dt><dd className="comparePart"><AnswerCard label="내가 선택한 답" value={q.choices?.find(o=>o.id===values[pair.label])?.text??values[pair.label]} recorded={submission.recorded} correct={values[pair.label]===pair.answer}/><AnswerCard label="정답" value={q.choices?.find(o=>o.id===pair.answer)?.text??pair.answer}/></dd>
 </div>)}</dl>
 const groups=new Map<number,NonNullable<Item['fields']>>()
 for(const field of q.fields??[]){
  const fields=groups.get(field.sourcePart)??[]
  fields.push(field);groups.set(field.sourcePart,fields)
 }
 const parts=new Map(Array.from(q.text.matchAll(/\((\d+)\)\s*([\s\S]*?)(?=\(\d+\)|$)/g),m=>[Number(m[1]),m[2].trim()]))
 return <dl className="partAnswers multiParts">{Array.from(groups,([part,fields])=><div key={part}>
  <dt>({part}) {parts.get(part)||fields[0].label}</dt>
  {fields.map(f=><dd key={f.id}>{fields.length>1&&<span>{f.label}</span>}<div className="comparePart"><AnswerCard label="내가 입력한 답" value={values[f.id]} recorded={submission.recorded} correct={accepts(f.grading,values[f.id]??'')}/><AnswerCard label="정답" value={f.answer+(f.grading.kind==='number'&&/^[+−–\d,.-]+$/.test(f.answer)?f.grading.unit:'')}/></div></dd>)}
 </div>)}</dl>
}
function AnswerKey({q,submission}:{q:Item;submission:Submission}){
 if(q.type==='multi'||q.type==='match')return <section className="answerKey"><h3>내 답변과 정답</h3><PartAnswers q={q} submission={submission}/></section>
 const index=q.choices?.findIndex(o=>o.id===q.answer)??-1
 const selected=q.choices?.findIndex(o=>o.id===submission.value)??-1
 const raw=typeof submission.value==='string'?submission.value:undefined
 return <div className="reviewCards">
  <AnswerCard label={q.type==='choice'?'내가 선택한 답':'내가 입력한 답'} number={selected+1} value={q.choices?.[selected]?.text??raw} correct={submission.correct} recorded={submission.recorded}/>
  <AnswerCard label="정답" number={index+1} value={q.choices?.[index]?.text??q.answer}/>
 </div>
}
function Explanation({q,number,correct,submission,course,close,finalAttempt}:{finalAttempt?:string;submission:Submission;q:Item;number:number;correct:boolean;course?:Course;close:()=>void}){
 const ref=useRef<HTMLDialogElement>(null)
 useLayoutEffect(()=>{
  const el=ref.current!,root=document.documentElement,overflow=root.style.overflow,opener=document.activeElement
  root.style.overflow='hidden';el.showModal()
  return ()=>{el.close();root.style.overflow=overflow;if(opener instanceof HTMLElement&&opener.isConnected)opener.focus({preventScroll:true})}
 },[])
 const Mark=correct?Check:X
 const status=<div className="answerStatus"><b>{String(number).padStart(2,'0')}</b><strong data-correct={correct}><Mark size={17}/>{correct?'정답입니다':'오답입니다'}</strong></div>
 const material=q.image||q.images?.length
 const {question,rows}=q.type==='match'?{question:q.text,rows:[]}:splitPrompt(q)
 return <dialog className={'resultDialog'+(material?' imageExplanation':'')} ref={ref} aria-labelledby="explanation-title" onCancel={e=>{if(e.target===e.currentTarget){e.preventDefault();close()}}} onClick={e=>{
  if(e.target!==e.currentTarget)return
  const r=e.currentTarget.getBoundingClientRect()
  if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)close()
 }}>
 <header><h2 id="explanation-title">정답 및 해설</h2><button type="button" aria-label="해설 닫기" onClick={close}><X size={22}/></button></header>
 <div className="explanationBody">{material?<>{status}<div className="imageAnswerLayout"><div>{q.caseText&&<CaseText text={q.caseText}/>}<QuestionMaterial key={q.id} item={q}/></div><section><h3 className="reviewPrompt"><PromptText text={question}/></h3>{rows.length>0&&<Statements rows={rows}/>}<AnswerKey q={q} submission={submission}/></section></div></>:
 <div className="answerLayout"><section>{status}<h3><PromptText text={question}/></h3>{rows.length>0&&<Statements rows={rows}/>}</section><AnswerKey q={q} submission={submission}/></div>}

 {q.explanation&&<section className="answerNote"><h3><Lightbulb size={18}/>해설</h3><p>{q.explanation}</p></section>}
 {q.lessons.length>0&&<section><h3>관련 학습 내용</h3><Lessons course={course} ids={q.lessons} finalAttempt={finalAttempt}/></section>}</div></dialog>
}
export function Results({r,exam,course,next,retry,final,data}:{final:boolean;data:LearningData;r:Result;exam:Exam;course?:Course;next?:Course;retry:()=>void}){
 const [selected,select]=useState<number|null>(null),qs=r.set.questions,max=qs.reduce((s,q)=>s+q.points,0)
 const wrong=qs.filter(q=>!r.marks[q.id].correct),review=[...new Set(wrong.flatMap(q=>q.lessons))]
 const item=selected===null?undefined:qs[selected]
 // Older submissions retain their original question snapshot. Fill only a missing explanation.
 const supplement=item&&!item.explanation&&exam.version===r.version
  ?exam.sets.find(set=>set.id===r.set.id)?.questions.find(q=>q.id===item.id&&q.text===item.text)?.explanation:undefined
 const completed=final&&r.passed&&data.courses.every(c=>{
  const record=data.records.find(v=>v.userId===data.userId&&v.courseId===c.id)
  return c.pages.every(page=>record?.completedPages?.includes(page.id))&&examHistory(c.id+'-quiz').some(attempt=>attempt.passed)
 })
 const Badge=r.passed?Trophy:BookOpen
 const title=completed?'전체 개념 학습을 완료했습니다!':r.passed?'최종 평가를 통과했습니다!':'최종 평가에 다시 도전해 보세요'
 const message=completed?'11개 코스의 학습을 모두 마치고 최종 평가를 통과했어요. 축하합니다!':r.passed?'전체 개념 퀴즈를 통과했어요.':'틀린 문제의 개념을 복습하고 다시 도전해 보세요.'
 return <div className="examResults">
 <section className={final?'exSummary finalSummary':'exSummary'} data-passed={r.passed}>
 {final&&<div className="finalIntro"><Badge size={36}/><small>ALPHA ACADEMY · FINAL QUIZ</small><h2>{title}</h2><p>{message}</p></div>}
 <div className="exScore"><svg viewBox="0 0 100 100" aria-hidden="true"><circle cx="50" cy="50" r="45"/>{r.score>0&&<circle cx="50" cy="50" r="45" pathLength="100" strokeLinecap="round" strokeDasharray={100*r.score/max+' 100'}/>}</svg><strong>{r.score}<small>/ {max}점</small></strong></div>
 <div className="resultStats">{final?<><h3>{r.passed?'최종 평가 통과':'최종 평가 미통과'}</h3>{!r.passed&&<p>통과까지 {r.passScore-r.score}점 부족</p>}</>:<><h2>{r.passed?'코스를 통과했어요!':'조금 더 복습해 볼까요?'}</h2><p>{r.passed?'이번 코스의 핵심 개념을 잘 이해했어요. 다음 단계의 학습을 시작해 보세요.':'아직 통과 기준에 도달하지 못했어요. 틀린 개념을 복습하고 다시 도전해 보세요.'}</p></>}
 <dl>{[['정답',qs.length-wrong.length+'문제'],['오답',wrong.length+'문제'],['통과 기준',r.passScore+'점']].map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></div></section>
 <section><h2>문제별 결과</h2><p>문제 번호를 선택하면 정답 및 해설을 확인할 수 있어요.</p><div className="resultNumbers">{qs.map((q,i)=>{
  const correct=r.marks[q.id].correct,Mark=correct?Check:X
  return <button key={q.id} data-correct={correct} aria-haspopup="dialog" aria-label={String(i+1)+'번 '+(correct?'정답':'오답')} onClick={()=>select(i)}>{i+1}<Mark size={18}/></button>
 })}</div></section>
 {!final&&review.length>0&&<section className="resultReview"><h2>복습이 필요한 학습 내용</h2><Lessons course={course} ids={review}/></section>}
 {final?<footer className="finalActions">
 <a className={r.passed?'primary':'secondary'} href={learningHref('final')}>학습실로 돌아가기</a>
 <button className={r.passed?'secondary':'primary'} onClick={retry}>다시 시험 보기</button>
 </footer>:<footer><a href={learningHref(course?.unitId??'final')}><ArrowLeft size={16}/>학습실로 돌아가기</a><div><button className={r.passed?'secondary':'primary'} onClick={retry}>다시 시험 보기</button>{r.passed&&next?.pages[0]&&<a className="primary" href={courseHref(next,next.pages[0].id)+'&activity=start'}>다음 코스 시작하기</a>}</div></footer>}
 {selected!==null&&item&&<Explanation finalAttempt={final?r.id:undefined} submission={{recorded:r.answers!=null,value:r.answers?.[item.id],correct:r.marks[item.id].correct}} q={supplement?{...item,explanation:supplement}:item} number={selected+1} correct={r.marks[qs[selected].id].correct} course={course} close={()=>select(null)}/>}</div>
}

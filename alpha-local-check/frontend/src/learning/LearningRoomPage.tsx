import {useId,useState} from 'react'
import {ExamScreen} from './exam/ExamScreen'
import {CourseScreen,num} from './CourseScreen'
import {QuizScreen} from './QuizScreen'
import {LockKeyhole,BookOpen,Trophy,Check,ArrowRight,NotebookPen} from 'lucide-react'
import {courseStatus,getLearningData} from './progress'
import {type LearningData,type Unit,type Course,type Quiz,type LearningRecord} from './mockData'
import './learning.css'
import {read} from '../onboarding/store'

import {learningPath,learningHref,courseHref,quizHref,type PathEntry} from './path'
const statusLabels={'not-started':'학습 전','in-progress':'학습 중',completed:'학습 완료'}
type OpenActivity=(id:string)=>void
function LearningProgress({done,total}:{done:number;total:number}){
 return <div className="lrProgress"><div><span>전체 학습 진행률</span><b>{done} / {total} 코스 완료</b></div><progress aria-label="전체 학습 진행률" value={done} max={total}/></div>
}
function LearningPathNode({entry,courses,selected,completed,choose}:{entry:PathEntry;courses:Course[];selected:boolean;completed:boolean;choose:()=>void}){
 const {Icon,unit}=entry
 const first=courses[0]?.number,last=courses[courses.length-1]?.number
 return <button type="button" aria-pressed={selected} onClick={choose}>
  <span className="lrCircle"><Icon aria-hidden="true"/>{completed&&<span className="lrCheck" aria-label="학습 완료"><Check size={14}/></span>}</span>
  <b>{entry.name}</b><small>{unit?'코스 '+first+(first===last?'':'~'+last):'종합 복습'}</small>
 </button>
}
function LockReason({reason}:{reason:string}){
 const id=useId(),[shown,setShown]=useState(false)
 return <span className="lrLock"><button aria-describedby={id} onClick={()=>setShown(true)} onBlur={()=>setShown(false)}><LockKeyhole size={16}/>잠김</button><span id={id} role="tooltip" data-shown={shown}>{reason}</span></span>
}
function CourseCard({course,record,quiz,reason}:{reason?:string;course:Course;record?:LearningRecord;quiz:Quiz}){
 const status=courseStatus(record)
 const restart=status==='completed'&&(!record?.lastPosition||record.completedPages?.length===course.pages.length)
 const label=restart?'다시 학습하기':status!=='not-started'?'이어서 학습하기':'학습하기'
 const done=record?.completedPages?.length??0
 return <article className={"lrCourse"+(reason?" lrLocked":"")}><div className="lrCourseMeta"><span><BookOpen size={20}/> COURSE {num(course.number)}</span><span>{reason&&<LockReason reason={reason}/>} {status==='completed'&&<Check size={15}/>} {statusLabels[status]}</span></div><h3>{course.title}</h3><p>{course.description}</p><small>세부 학습 {course.pages.length}개 · {record?.legacyCompleted&&!done?'기존 코스 완료 기록':done+'개 완료'}</small><div className="lcCardActions">{reason?<><button disabled>{label}</button><button disabled>개념 퀴즈</button></>:<><a href={courseHref(course,restart?course.pages[0].id:record?.lastPosition)+(restart?'&activity=review':'')}>{label} <ArrowRight size={15}/></a><a href={quizHref(quiz)}>개념 퀴즈</a></>}</div></article>
}
function QuizAction({quiz,open,reason}:{reason?:string;quiz:Quiz;open:OpenActivity}){
 const final=quiz.type==='final'
 const Icon=final?Trophy:NotebookPen
 return <section className={'lrQuiz'+(final?' lrFinal':'')}><Icon size={final?42:28} aria-hidden="true"/><div><h3>{quiz.title}</h3><p>{quiz.description}</p></div>{reason&&<LockReason reason={reason}/>}<button disabled={!!reason} className="primary" onClick={()=>open(quiz.id)}>{final?'퀴즈 시작하기':'문제풀기'}</button></section>
}
export function LearningRoomPage({data=getLearningData(),unitId}:{data?:LearningData;unitId:string|null}){
 if(data.historyUnavailable)return <main className="learningRoom"><h1>학습실</h1><p role="status">학습 기록을 불러오지 못했어요. 브라우저 저장소를 확인해 주세요.</p></main>
 const entries=learningPath(data)
 const final=data.quizzes.find(q=>q.type==='final')!
 const selected=(entries.find(entry=>entry.id===unitId)??entries[0]).id
 const params=new URLSearchParams(location.hash.split('?')[1])
 const unit=data.units.find(u=>u.id===selected)
 const records=new Map(data.records.filter(r=>r.userId===data.userId).map(r=>[r.courseId,r]))
 function status(id:string){return courseStatus(records.get(id))}
 const count=(courses:Course[])=>courses.filter(c=>status(c.id)==='completed').length
 const unitCourses=(u:Unit)=>data.courses.filter(c=>c.unitId===u.id&&u.courseIds.includes(c.id)).sort((a,b)=>a.order-b.order)
 const activeQuiz=data.quizzes.find(q=>q.id===params.get('quiz')),course=data.courses.find(c=>c.id===params.get('course'))
 const profile=read().profile!
 const finalReason=profile.final?undefined:'전체 11개 코스 시험에 합격하면 종합 평가에 응시할 수 있습니다.'
 function lockReason(c?:Course){
  if(!c||profile.courses.includes(c.id))return
  const prior=data.courses.find(prev=>prev.number===c.number-1)
  return prior?'코스 '+prior.number+' '+prior.title+' 시험에서 70점 이상 획득하면 학습할 수 있습니다.':'이전 코스를 먼저 완료해 주세요.'
 }
 const denied=activeQuiz?.type==='final'?finalReason:lockReason(activeQuiz?data.courses.find(c=>c.id===activeQuiz.courseId):course)
 if(denied)return <main className="learningRoom"><h1><LockKeyhole size={22}/> 학습 접근 안내</h1><p>{denied}</p><a className="secondary" href={learningHref(activeQuiz?.unitId??course?.unitId??selected)}>학습실로 돌아가기</a></main>
 if(activeQuiz?.exam)return <ExamScreen key={activeQuiz.id} quiz={activeQuiz} exam={activeQuiz.exam} data={data}/>
 if(activeQuiz)return <QuizScreen key={activeQuiz.id} quiz={activeQuiz} data={data}/>
 if(course)return <CourseScreen key={course.id} course={course} unit={data.units.find(u=>u.id===course.unitId)!} record={records.get(course.id)} quiz={data.quizzes.find(q=>q.courseId===course.id)!} params={params}/>
 function open(id:string){const q=data.quizzes.find(q=>q.id===id);if(q)location.hash=quizHref(q)}
 function choose(id:string){location.hash=learningHref(id)}
 const courses=unit?unitCourses(unit):[]
 return <main className="learningRoom"><header className="lrHeader"><div><h1>학습실</h1><small>{profile.level} · {profile.free?"자유 학습":"순차 학습"}</small><p>기초부터 차근차근, 나만의 투자 지식을 쌓아보세요.</p></div><LearningProgress done={count(data.courses)} total={data.courses.length}/></header>
 <nav className="lrPath" aria-label="학습 영역">{entries.map(entry=>{
 const list=entry.unit?unitCourses(entry.unit):[]
 return <LearningPathNode key={entry.id} entry={entry} courses={list} selected={entry.id===selected} completed={list.length>0&&count(list)===list.length} choose={()=>choose(entry.id)}/>
 })}</nav>
 <div className="lrDetail" key={selected}>{unit?<><header className="lrUnit"><div><small>UNIT {String(unit.order).padStart(2,'0')}</small><h2>{unit.name}</h2><p>총 {courses.length}개의 코스</p></div><b>{count(courses)} / {courses.length} 코스 완료</b></header>
 <div className="lrGrid">{courses.map(c=><CourseCard reason={lockReason(c)} key={c.id} course={c} record={records.get(c.id)} quiz={data.quizzes.find(q=>q.courseId===c.id)!}/>)}</div></>:<QuizAction reason={finalReason} quiz={final} open={open}/>}</div>
 </main>
}

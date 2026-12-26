import {grade,type Session,type Result} from './exam/model'
import {learningDemo,historicalExamples,type LearningData,type Course,type Quiz,type LearningRecord} from './mockData'
import {learningHref} from './path'
import {getTokens,onAuthChange} from '../api/client'
import {getLessonProgress,putCourseProgress,resetLessonProgress} from '../api/me'
import {newRef} from '../api/ref'

export const learningKey='aa-learning-history-v2'
export const learningChanged='aa-learning-changed'
export type Attempt={startedAt:string;completedAt?:string;answers:Record<string,string>;correct?:number;total?:number}
// dirty: 아직 서버에 보내지 못한 코스
type History={examResults?:Record<string,Result[]>;examEpoch?:string;records:LearningRecord[];attempts:Record<string,Attempt>;dirty?:string[]}
// 로그인하면 계정별 칸에 저장하고 서버와 맞춘다. 비로그인 기록은 learningKey에 따로 두고 계정으로 옮기지 않는다.
function userId():string|null{
 try{const t=getTokens();if(!t)return null
  return String(JSON.parse(atob(t.access_token.split('.')[1].replace(/-/g,'+').replace(/_/g,'/'))).sub)}catch{return null}
}
const keyFor=(id:string|null)=>id?learningKey+':u'+id:learningKey
function historyData(key=keyFor(userId())):History{
 const raw=localStorage.getItem(key)
 if(raw===null)return {records:[],attempts:{}}
 const history:History=JSON.parse(raw)
 if(!Array.isArray(history.records)||!history.attempts||typeof history.attempts!=='object')throw Error('학습 기록을 읽을 수 없어요.')
 return history
}
const timestamp=(date:string|null)=>Date.parse(date??'')||0
function actualRecords(rows:LearningRecord[]){
 const byCourse=new Map<string,LearningRecord>()
 for(const row of rows){
  const course=learningDemo.courses.find(c=>c.id===row.courseId)
  if(row.userId!==learningDemo.userId||!course)continue
  const sample=historicalExamples.find(e=>e.courseId===course.id)
  const pages=course.pages.filter(p=>row.completedPages?.includes(p.id)).map(p=>p.id)
  if(sample&&!pages.length&&sample.lastStudiedAt===row.lastStudiedAt&&sample.completedAt===row.completedAt&&sample.status===row.status&&sample.lastPosition===row.lastPosition&&sample.progress===row.progress)continue
  // Older saves could inherit the demo completion date while recording genuine lesson visits.
  const seeded=!!sample?.completedAt&&row.completedAt===sample.completedAt&&row.legacyCompleted===true
  const prior=byCourse.get(course.id)
  const ids=[...new Set([...(prior?.completedPages??[]),...pages])]
  const completed=!!prior?.completed||(!seeded&&courseStatus(row)==='completed')||ids.length===course.pages.length
  const latest=prior&&timestamp(prior.lastStudiedAt)>timestamp(row.lastStudiedAt)?prior:row
  const dates=[prior?.completedAt,seeded?null:row.completedAt].filter((d):d is string=>!!d).sort((a,b)=>timestamp(a)-timestamp(b))
  byCourse.set(course.id,{...latest,completed,completedPages:ids,legacyCompleted:completed&&ids.length<course.pages.length,
   completedAt:completed?(dates[0]??latest.lastStudiedAt):null,
   progress:Math.round(100*ids.length/course.pages.length),status:completed?'completed':ids.length||latest.lastStudiedAt?'in-progress':'not-started'})
 }
 return [...byCourse.values()]
}
/** 지금 계정(또는 비로그인) 칸에 학습 기록이 있는지 */
export function hasLearningHistory(){return localStorage.getItem(keyFor(userId()))!==null}
export function getLearningData():LearningData{
 try{return {...learningDemo,records:actualRecords(historyData().records)}}catch{return {...learningDemo,records:[],historyUnavailable:true}}
}
export function getAttempt(id:string){try{return historyData().attempts[id]}catch{return undefined}}
async function updateHistory(edit:(h:History)=>void,key=keyFor(userId())){
 function write(){const history=historyData(key);edit(history);localStorage.setItem(key,JSON.stringify(history));window.dispatchEvent(new Event(learningChanged))}
 if(navigator.locks)await navigator.locks.request(learningKey,write);else write()
}
async function push(courseId:string,id:string){
 const r=historyData(keyFor(id)).records.find(r=>r.courseId===courseId)
 if(!r||userId()!==id)return
 await putCourseProgress(courseId,{status:r.completed?'done':'started',pages:r.completedPages??[],last_position:r.lastPosition})
 await updateHistory(h=>{const now=h.records.find(x=>x.courseId===courseId)
  if(now?.lastStudiedAt===r.lastStudiedAt)h.dirty=h.dirty?.filter(c=>c!==courseId)},keyFor(id))
}
/** 서버 기록을 받아 이 계정의 칸을 맞춘다. 못 보낸 코스는 합쳐서 다시 보낸다 */
async function syncLearning(){
 const id=userId()
 if(!id)return
 const rows=await getLessonProgress()
 if(userId()!==id)return
 await updateHistory(h=>{
  const dirty=new Set(h.dirty??[])
  const local=new Map(h.records.map(r=>[r.courseId,r]))
  const next=new Map(h.records.filter(r=>dirty.has(r.courseId)).map(r=>[r.courseId,r]))
  for(const row of rows){
   const course=learningDemo.courses.find(c=>c.id===row.course_key)
   if(!course)continue
   const kept=local.get(course.id),mine=dirty.has(course.id)?kept:undefined
   const ids=new Set([...row.pages,...(mine?.completedPages??[])].filter(p=>course.pages.some(x=>x.id===p)))
   const completed=course.pages.every(p=>ids.has(p.id))
   // 읽기 허용 범위·스크롤 위치는 이 기기에만 두고, 서버에서 받은 완료 페이지까지는 열어 둔다
   const access=new Set([...(kept?.readerAccess??[]),...ids])
   next.set(course.id,{...kept,userId:learningDemo.userId,courseId:course.id,status:completed?'completed':'in-progress',completed,
    progress:Math.round(ids.size/course.pages.length*100),completedPages:[...ids],readerAccess:kept?.readerAccess?[...access]:undefined,
    lastStudiedAt:mine?.lastStudiedAt??row.updated_at,lastPosition:mine?.lastPosition??row.last_position,
    completedAt:completed?row.completed_at??mine?.completedAt??row.updated_at:null,legacyCompleted:undefined})
  }
  h.records=[...next.values()]
 },keyFor(id))
 for(const c of historyData(keyFor(id)).dirty??[])await push(c,id)
}
let syncedFor:string|null=null
function authChanged(){
 const id=userId()
 if(id===syncedFor)return
 syncedFor=id
 window.dispatchEvent(new Event(learningChanged))
 syncLearning().catch(()=>{if(syncedFor===id)syncedFor=null}) // 실패하면 다음 로그인 확인 때 다시
}
onAuthChange(authChanged)
authChanged()
export async function resetLearning(){
 const id=userId()
 if(id)await resetLessonProgress() // 서버가 먼저. 실패하면 화면 기록도 그대로 둔다
 return updateHistory(h=>{localStorage.removeItem('alpha-home-demo-v1');localStorage.setItem('aa-learning-cleared','1');h.records=[];h.attempts={};h.dirty=[];h.examResults={};h.examEpoch=newRef()},keyFor(id))
}
export function saveAttempt(quiz:Quiz,attempt:Attempt){
 if(!quiz.questions.length)throw Error('개념 퀴즈를 준비하고 있어요.')
 return updateHistory(h=>{h.attempts[quiz.id]=attempt})
}
export function availableLessons(course:Course,record?:LearningRecord){
 const completed=new Set(record?.completedPages)
 const access=new Set(record?.readerAccess)
 // Preserve legacy access through the last saved lesson, including section-N bookmarks.
 if(record&&!record.readerAccess){
  const last=course.pages.find(p=>p.id===record.lastPosition||'section-'+p.number===record.lastPosition)
  for(const page of course.pages)if(record.completed||page.number<=(last?.number??0))access.add(page.id)
 }
 for(const id of completed)access.add(id)
 const frontier=course.pages.find(p=>!completed.has(p.id))
 if(frontier)access.add(frontier.id)
 return access
}

export async function recordLesson(course:Course,pageId:string,complete=false,destination=pageId,scrollTop=0){
 const page=course.pages.find(p=>p.id===pageId)
 if(!page||(complete&&!page.published))throw Error('완료할 수 없는 페이지예요.')
 const id=userId()
 await updateHistory(h=>{
  const current=actualRecords(h.records).find(r=>r.courseId===course.id)
  const access=availableLessons(course,current)
  if(!access.has(pageId))throw Error('이전 소단원을 먼저 학습해 주세요.')
  const ids=new Set(current?.completedPages)
  if(complete)ids.add(pageId)
  const next=course.pages.find(p=>!ids.has(p.id))
  if(next)access.add(next.id)
  if(complete&&course.pages[page.number])access.add(course.pages[page.number].id)
  if(!access.has(destination))throw Error('학습할 수 없는 위치예요.')
  const now=new Date().toISOString(),all=course.pages.every(p=>ids.has(p.id))
  const completed=all||!!current?.completed
  const row:LearningRecord={...current,courseId:course.id,userId:learningDemo.userId,
   readerAccess:[...access],completedPages:[...ids],lastPosition:destination,scrollTop,
   lastStudiedAt:now,completedAt:completed?(current?.completedAt??now):null,completed,
   progress:Math.round(ids.size/course.pages.length*100),status:completed?'completed':'in-progress'}
  const saved=h.records.find(r=>r.courseId===course.id&&r.userId===learningDemo.userId)
  if(saved)Object.assign(saved,row);else h.records.push(row)
  if(id&&(complete||!current||current.lastPosition!==destination))h.dirty=[...new Set([...(h.dirty??[]),course.id])]
 },keyFor(id))
 if(id&&historyData(keyFor(id)).dirty?.includes(course.id))void push(course.id,id).catch(()=>{}) // 못 보내면 dirty에 남아 다음 접속 때 다시 보낸다
}

export function saveReaderScroll(courseId:string,pageId:string,top:number){
 return updateHistory(h=>{
  const row=h.records.find(r=>r.courseId===courseId&&r.userId===learningDemo.userId)
  if(row?.lastPosition===pageId)row.scrollTop=top
 })
}
export function courseStatus(record?:LearningRecord){
 return record?.completed?'completed':record?.status??'not-started'
}
type Destination={courseId:string;unitId:string;mode:'resume'|'review';position:string|null}
export function activityHref(target:Destination){
 const params=new URLSearchParams({course:target.courseId,activity:target.mode})
 if(target.position)params.set('position',target.position)
 return learningHref(target.unitId)+'&'+params
}
export function learningSummary(data:LearningData,allowed=data.courses.map(c=>c.id)){
 const courses=data.courses,records=data.records.filter(r=>r.userId===data.userId)
 const completed=records.filter(r=>courseStatus(r)==='completed')
 const latest=records.filter(r=>allowed.includes(r.courseId)&&courseStatus(r)!=='not-started').sort((a,b)=>timestamp(b.lastStudiedAt)-timestamp(a.lastStudiedAt))[0]
 const lastDone=completed.filter(r=>allowed.includes(r.courseId)).sort((a,b)=>timestamp(b.completedAt)-timestamp(a.completedAt))[0]
 const resumeCourse=courses.find(c=>c.id===latest?.courseId)??courses.find(c=>allowed.includes(c.id))
 const reviewCourse=courses.find(c=>c.id===lastDone?.courseId)
 const pages=resumeCourse?.pages??[],ids=new Set(latest?.completedPages??[])
 const last=pages.find(p=>p.id===latest?.lastPosition||'section-'+p.number===latest?.lastPosition)
 const position=last&&(latest?.readerAccess||!ids.has(last.id))?last:pages.find(p=>p.number>(last?.number??0)&&!ids.has(p.id))??pages.find(p=>!ids.has(p.id))??last??pages[0]
 const resume:Destination|null=resumeCourse?{courseId:resumeCourse.id,unitId:resumeCourse.unitId,mode:'resume',position:position?.id??null}:null
 const review:Destination|null=reviewCourse?{courseId:reviewCourse.id,unitId:reviewCourse.unitId,mode:'review',position:reviewCourse.pages[0]?.id??null}:null
 return {total:courses.length,done:completed.length,lessonTotal:courses.reduce((n,c)=>n+c.pages.length,0),
  lessonDone:records.reduce((n,r)=>n+(r.completedPages?.length??0),0),resumeDone:ids.size,
  resume,review,resumeCourse,reviewCourse,last,hasRecord:!!latest}
}

export function examHistory(id:string):Result[]{
 try{return historyData().examResults?.[id]??[]}catch{return []}
}
export function examEpoch(){return historyData().examEpoch??'initial'}
export async function submitExam(session:Session,epoch:string){
 let result=grade(session)
 await updateHistory(h=>{
  if((h.examEpoch??'initial')!==epoch)throw Error('학습 기록이 초기화되었어요. 새 시험을 시작해 주세요.')
  const records=((h.examResults??={})[session.quizId]??=[])
  const existing=records.find(r=>r.id===session.id)
  if(existing){result=existing;return}
  if(records.length+1!==session.sequence)throw Error('다른 창에서 시험이 제출되었어요. 새로고침해 주세요.')
  records.push(result)
 })
 return result
}

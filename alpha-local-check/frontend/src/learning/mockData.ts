import finalData from './exam/comprehensive-quiz-data.json'
import {courseExams} from './exam/courseExams'
import {courseOneExam} from './exam/courseOne'
import type {Exam} from './exam/model'
import {syllabus} from './syllabus'
import {content,type Lesson,type Block} from './lessonContent'
export type LearningStatus = 'not-started' | 'in-progress' | 'completed'
export interface LearningRecord {
 userId:string
 courseId:string
 status:LearningStatus
 progress:number
 lastStudiedAt:string|null
 lastPosition:string|null
 completedAt:string|null
 readerAccess?:string[]
 scrollTop?:number
 completedPages?:string[]
 legacyCompleted?:boolean
 completed:boolean
}
type IconName='brain'|'book'|'building'|'chart'|'portfolio'
export interface Unit {
 id:string
 name:string
 order:number
 icon:IconName
 courseIds:string[]
 description:string
}
export interface Course {
 id:string
 unitId:string
 number:number
 title:string
 description:string
 goal:string
 pages:Lesson[]
 order:number
}
export interface Question {id:string;type:'single-choice';text:string;choices:{id:string;text:string}[];answer?:string;explanation?:string;lessonId?:string;materials?:Block[]}
export interface Quiz {
 exam?:Exam
 courseId:string|null
 questions:Question[]
 id:string
 unitId:string|null
 type:'practice'|'final'
 title:string
 description:string
}
const definitions: [string,string,IconName,number[]][]=[
 ['mindset','투자의 마음가짐','brain',[1]],
 ['basics','주식의 기초','book',[2]],
 ['company','기업 분석','building',[3,4,5,6]],
 ['price','차트와 가격 분석','chart',[7,8,9]],
 ['portfolio','시장과 포트폴리오','portfolio',[10,11]]
]
const units:Unit[]=definitions.map(([id,name,icon,numbers],i)=>({
 id,name,icon,order:i+1,courseIds:numbers.map(n=>'course-'+n),description:name+'의 기초 개념을 살펴봐요.'
}))
const descriptions=['투자 판단의 근거와 위험을 점검해요.','기업의 지분과 주식 시장의 작동 방식을 알아봐요.','공시와 사업보고서에서 기업 정보를 찾아요.','재무제표로 기업의 자산과 이익, 현금을 읽어요.','이익·순자산·배당을 기준으로 지표를 비교해요.','성장률과 시장 규모, 경쟁 우위를 살펴봐요.','가격과 거래량을 표현하는 다양한 차트를 읽어요.','기간별 가격 추세와 변동성을 구분해요.','투자 규칙을 정의하고 검증의 한계를 살펴봐요.','금리와 물가, 환율이 기업에 미치는 영향을 알아봐요.','위험을 나누고 자산 비중을 점검해요.']
const courses:Course[]=definitions.flatMap(([unitId,,,numbers])=>numbers.map((number,i)=>{
 const id='course-'+number,definition=syllabus[number-1],description=descriptions[number-1]
 return {id,unitId,number,order:i+1,title:definition.title,description,goal:description,
  pages:definition.lessons.map((title,j)=>{const key=number+'-'+(j+1),blocks=content[key]??[]
   return {id:key,courseId:id,number:j+1,order:j+1,title,advanced:title.includes('(심화)'),published:blocks.length>0,blocks}
  })}
}))
const quizzes:Quiz[]=courses.map(c=>({id:c.id+'-quiz',courseId:c.id,unitId:c.unitId,type:'practice',title:c.title+' 개념 퀴즈',description:'학습한 개념을 문제로 확인해 보세요.',questions:[],exam:c.number===1?courseOneExam:courseExams[c.number]}))
quizzes.push({id:'final',courseId:null,unitId:null,type:'final',title:'전체 개념 퀴즈',description:'지금까지 배운 투자 개념을 종합적으로 확인해 보세요.',questions:[],exam:finalData as Exam})
export interface LearningData {
 units:Unit[]
 courses:Course[]
 quizzes:Quiz[]
 userId:string
 records:LearningRecord[]
 historyUnavailable?:boolean
}
// Fixture dates are independent of the user's clock and browsing history.
export const historicalExamples:LearningRecord[]=[1,2,3,4,5].map(n=>{
 const finished='2026-11-'+String(19+n)+'T09:00:00+09:00'
 return {userId:'demo',courseId:'course-'+n,status:'completed',progress:100,completed:true,
  completedAt:finished,lastStudiedAt:finished,lastPosition:null}
})
historicalExamples.push({userId:'demo',courseId:'course-7',status:'in-progress',progress:25,completed:false,
 completedAt:null,lastStudiedAt:'2026-11-26T10:00:00+09:00',lastPosition:'section-2'})
export const learningDemo:LearningData={units,courses,quizzes,userId:'demo',records:[]}

import {Brain,BookOpen,Building2,ChartLine,ChartPie,Trophy} from 'lucide-react'
import {learningDemo,type LearningData} from './mockData'

const icons={brain:Brain,book:BookOpen,building:Building2,chart:ChartLine,portfolio:ChartPie}
export function learningPath(data:LearningData){
 const units=[...data.units].sort((a,b)=>a.order-b.order)
 const final=data.quizzes.find(q=>q.type==='final')!
 return [
  ...units.map(unit=>({id:unit.id,name:unit.name,Icon:icons[unit.icon],unit})),
  {id:final.id,name:final.title,Icon:Trophy,unit:undefined}
 ]
}
export const learningEntries=learningPath(learningDemo)
export type PathEntry=typeof learningEntries[number]
export function learningHref(id:string){
 return '#/'+encodeURIComponent('학습실')+'?'+new URLSearchParams({unit:id})
}

export function courseHref(course:{id:string;unitId:string},position?:string|null,finished=false){
 const params=new URLSearchParams({course:course.id})
 if(position)params.set('position',position)
 if(finished)params.set('finished','1')
 return learningHref(course.unitId)+'&'+params
}
export function quizHref(quiz:{unitId:string|null;id:string}){return learningHref(quiz.unitId??'final')+'&quiz='+encodeURIComponent(quiz.id)}

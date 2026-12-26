import {questions} from './questions'
export type QuestionId=keyof typeof questions
export type Answers=Partial<Record<QuestionId,number>>
export type Page=QuestionId|'result'|'notice'
export type Draft={page:Page;answers:Answers;checks:boolean[]}
export const fresh=():Draft=>({page:'K1',answers:{},checks:[false,false,false]})
export const traits=[
 ['warren-buffett','기업 가치 중심','기업의 내재가치, 기업 분석, 안전마진','#E7EDF6'],
 ['michael-burry','저평가·역발상 중심','저평가 기업, 독립적 판단, 기업 분석','#F8EFE5'],
 ['cathie-wood','혁신 성장 중심','미래 기술, 성장 가능성, 혁신 기업','#F8EAF1'],
 ['richard-dennis','추세 추종 중심','가격 흐름, 매매 규칙, 일관성','#EFEBF6'],
 ['ray-dalio','거시경제·자산 배분 중심','경제 흐름, 분산투자, 위험 관리','#E5F1F0'],
 ['cliff-asness','데이터·퀀트 중심','통계적 규칙, 데이터 분석, 전략 검증','#EAEEF0']
] as const
export function path(a:Answers):QuestionId[]{return a.K1===0?['K1','P1','P2','P3']:['K1','K2','K3','P1','P2','P3']}
export function valid(a:Answers,q:QuestionId){const n=a[q];return n!==undefined&&Number.isInteger(n)&&n>=0&&n<questions[q].options.length}
export function match(a:Answers){
 if(!path(a).every(q=>valid(a,q)))throw Error('모든 진단 문항에 답해 주세요.')
 const scores=[0,0,0,0,0,0],first=[[0,1,2],[3],[5],[4]][a.P1!]
 first.forEach(i=>scores[i]++)
 scores[a.P2!]+=2;scores[a.P3!]+=2
 const max=Math.max(...scores),winner=scores[a.P2!]===max?a.P2!:scores.indexOf(max)
 const reason=([['P1',first.includes(winner)],['P2',a.P2===winner],['P3',a.P3===winner]] as const)
 .filter(([,matches])=>matches).map(([q])=>'“'+questions[q].options[a[q]!]+'”').join(', ')+' 선택이 이 투자 관점과 가까워요.'
 return {persona:traits[winner][0],level:a.K1!==0&&a.K2===1&&a.K3===2?'경험자':'입문자',reason}
}

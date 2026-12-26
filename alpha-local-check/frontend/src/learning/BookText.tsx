import {revisedCheck} from './textbook/RevisedCheck'
import {ChartActivity,chartAnchors} from './textbook/ChartActivity'
import {useState} from 'react'
import Markdown,{type Components} from 'react-markdown'
import remarkGfm from 'remark-gfm'
import {ExpandedMaterial} from './exam/ImageViewer'
import {learningDemo} from './mockData'
import {courseHref} from './path'
import {Activity, Diagram} from './textbook/Activity'
import {MarketActivity} from './textbook/MarketActivity'
import {FinanceActivity,financeAnchors} from './textbook/FinanceActivity'
import sizes from './bookImageSizes.json'

const urls=import.meta.glob<string>('./book-images/*.webp',{eager:true,query:'?url',import:'default'})
function BookImage({src,alt}:{src:string;alt:string}){
 const [open,setOpen]=useState(false)
 const file=src.split('/').pop() as keyof typeof sizes
 const url=urls['./book-images/'+file]
 const [width,height]=sizes[file]
 const label=file==='8-1-01.webp'?'상승 추세, 하락 추세 및 횡보':alt.replace(/^\d+(?:-\d+)?_/,'').replace(/\.png$/i,'').replaceAll('_',' ')
 return <><button className="bookFigure" aria-label={label+' 확대 보기'} onClick={()=>setOpen(true)}>
 <img src={url} width={width} height={height} alt={label}/></button>
 {open&&<ExpandedMaterial image={url} label={label} close={()=>setOpen(false)}/>}</>
}
function linkReferences(text:string){
 return text.replace(/(→\s*)(\d+-\d+(?:,\s*\d+-\d+)*)/g,(_,arrow:string,refs:string)=>
  arrow+refs.replace(/\d+-\d+/g,id=>{
   const course=learningDemo.courses.find(c=>c.pages.some(p=>p.id===id))
   return course?'['+id+']('+courseHref(course,id)+')':id
  }))
}
import {topicStarts,Equation,prepareEquations} from './textbook/Reading'
const bookComponents:Components={
  h2:({children})=><h2 className={typeof children==='string'&&topicStarts.has(children)?'topicStart':undefined}>{children}</h2>,
  strong:({children})=>typeof children==='string'&&children.startsWith('∷')?<Equation source={children.slice(1)}/>:<strong>{children}</strong>,
  img:({src,alt})=><BookImage src={src!} alt={alt??''}/>,
  table:({children})=><div className="lcTable"><table>{children}</table></div>,
  a:({href,children})=><a href={href} target={href?.startsWith('https://')?'_blank':undefined} rel="noreferrer">{children}</a>
}
const textbookComponents:Components={
 ...bookComponents,
 p:({children})=>{
  const anchor=typeof children==='string' && children.match(/^\[\[component:([a-z0-9-]+)\]\]$/)
  return anchor ? <Activity key={anchor[1]} id={anchor[1]}/> : <p>{children}</p>
 },
 img:({src,alt})=><Diagram file={src?.split('/').pop()??''} caption={alt??''}/>
}
const marketComponents:Components={
 ...bookComponents,
 p:({children})=>{
  const anchor=typeof children==='string' && children.match(/^\[\[component:([a-z0-9-]+)\]\]$/)
  return anchor ? revisedCheck(anchor[1]) ?? <MarketActivity key={anchor[1]} id={anchor[1]}/> : <p>{children}</p>
 },
 img:({src,alt})=><Diagram zoomable file={src?.split('/').pop()??''} caption={alt??''}/>
}
const financeComponents:Components={
 ...marketComponents,
 p:({children})=>{
  const anchor=typeof children==='string' && children.match(/^\[\[component:([a-z0-9-]+)\]\]$/)
  return anchor ? revisedCheck(anchor[1]) ?? <FinanceActivity key={anchor[1]} id={anchor[1]}/> : <p>{children}</p>
 },
 img:({src,alt})=>{
  const file=src?.split('/').pop()??''
  const caption=file==='depreciation.svg'?alt+' · 5년 정액법, 잔존가치 0 가정':alt
  return <Diagram zoomable file={file} caption={caption??''}/>
 }
}
const chartComponents:Components={
 ...bookComponents,
 p:({children})=>{
  const anchor=typeof children==='string' && children.match(/^\[\[component:([a-z0-9-]+)\]\]$/)
  return anchor ? revisedCheck(anchor[1]) ?? <ChartActivity key={anchor[1]} id={anchor[1]}/> : <p>{children}</p>
 },
 img:({src,alt})=><Diagram zoomable file={src?.split('/').pop()??''} caption={alt??''}/>
}
// 괄호·따옴표로 끝난 굵은 글씨 바로 뒤에 조사가 붙으면 마크다운이 **를 그대로 보여 준다. 보이지 않는 글자를 넣어 굵게 만든다(수식 ∷ 표시는 제외).
const boldFix=(s:string)=>s.replace(/\*\*([^*\n]+)\*\*/g,(m,t:string)=>t.startsWith('∷')?m:'**'+(/^[\p{P}\p{S}]/u.test(t)?'\u200b':'')+t+(/[\p{P}\p{S}]$/u.test(t)?'\u200b':'')+'**')
export function BookText({text}:{text:string}){
 text=boldFix(prepareEquations(text))
 const marker=text.match(/<!-- component:\s*([\w-]+) -->/)
 if(marker || (!text.includes('[[component:') && text.includes('](../visuals/'))){
  const body=text.replace(/<!-- component:\s*([\w-]+) -->/g,'[[component:$1]]')
  if(marker && (chartAnchors.has(marker[1]) || marker[1]==='check-6-1' || marker[1]==='check-9-3'))return <div className="textbook marketBook financeBook chartBook">
    <Markdown remarkPlugins={[[remarkGfm,{singleTilde:false}]]} components={chartComponents}>{body}</Markdown>
  </div>
  const finance=marker && financeAnchors.has(marker[1])
  const lesson=<div className={finance?'textbook marketBook financeBook':'textbook marketBook'}>
    <Markdown remarkPlugins={[[remarkGfm,{singleTilde:false}]]} components={finance?financeComponents:marketComponents}>{body}</Markdown>
  </div>
  return lesson
 }
 if(text.includes('[[component:'))return <div className="textbook"><Markdown remarkPlugins={[remarkGfm]} components={textbookComponents}>{text}</Markdown></div>
 return <Markdown remarkPlugins={[[remarkGfm,{singleTilde:false}]]} components={bookComponents}>{linkReferences(text)}</Markdown>
}

import {useEffect,useLayoutEffect,useRef,useState} from 'react'
import brandMark from './assets/brand-violet.svg?inline'
import {ChevronDown,Settings} from 'lucide-react'
import {SettingsDialog} from './settings/SettingsDialog'
import {ThemeSwitch} from './HeaderTools'
import {AccountMenu} from './AccountMenu'
import {learningEntries,learningHref} from './learning/path'
import {groups,personas} from './data'

export function href(group='',name='',section=''){
 return '#/'+[group,name,section].filter(Boolean).map(encodeURIComponent).join('/')
}
export function readRoute(){
 try{
  const [segment='',name='',section='']=location.hash.slice(2).split('?')[0].split('/').map(decodeURIComponent)
  const group=segment==='배우기'?'학습실':segment==='내 노트'?'투자 노트':segment
  if((group==='학습실'||group==='시장 브리핑')&&name==='대가들의 논쟁')return {group:'투자자 탐구',name}
  if(group==='투자 노트'&&new URLSearchParams(location.hash.split('?')[1]).has('trade'))return {group:'실습실',name:'보유 자산'}
  if(group==='과거 시뮬레이션'||group==='투자 노트')return {group:'실습실',name:group}
  if(group==='실습실'){
   if(name==='가상 매매')return {group,name:section==='종목 탐색'?section:'보유 자산'}
   if(name==='과거 시뮬레이션'||name==='투자 노트'||name==='보유 자산')return {group,name}
   return {group,name:'종목 탐색'}
  }
  const aliases:Record<string,Record<string,string>>={
   '학습실':{'개념 코스':'기초 개념 코스','인물 코스':'투자 전략 코스'},
   '시장 브리핑':{'지금 시장':'오늘의 시장 이슈'}
  }
  const target=aliases[group]?.[name]||name
  if(Object.hasOwn(groups,group))return {group,name:groups[group].includes(target)?target:''}
 }catch{}
 return {group:'',name:''}
}
export function MenuLinks({group,active,close}:{group:string,active?:string,close?:()=>void}){
 if(group==='학습실'){
  const route=readRoute()
  const query=new URLSearchParams(location.hash.split('?')[1]).get('unit')
  const selected=route.group===group&&!route.name?(learningEntries.find(e=>e.id===query)??learningEntries[0]).id:null
  return <>{learningEntries.map(({id,name,Icon})=><a key={id} href={learningHref(id)} className="learningMenuLink" aria-current={id===selected?'page':undefined} onClick={close}><Icon size={16} aria-hidden="true"/>{name}</a>)}</>
 }
 const route=readRoute()
 if(route.group===group){
  active=group==='실습실'&&['종목 탐색','보유 자산'].includes(route.name)?'가상 매매':route.name||groups[group][0]
 }
 const links=(names:string[])=>names.map(n=><a key={n} href={href(group,n,group==='실습실'&&n==='가상 매매'?'종목 탐색':'')} aria-current={active===n?'page':undefined} onClick={close}>{n}</a>)
 if(group!=='투자자 탐구')return <>{links(groups[group])}</>
 const analysts=personas.map(p=>p.name)
 const tracks:[string,string[]][]=[
  ['기업·시장 분석 트랙',analysts],
  ['규칙 기반 트랙',groups[group].filter(n=>!analysts.includes(n)&&n!=='대가들의 논쟁')],
  ['콘텐츠',['대가들의 논쟁']]
 ]
 return <>{tracks.map(([label,names])=><section key={label} className="track"><small>{label}</small>{links(names)}</section>)}</>
}
export function Navigation({active,initialSettings=false}:{active:string;initialSettings?:boolean}){
 const [expanded,setExpanded]=useState('')
 const [settingsOpen,setSettingsOpen]=useState(initialSettings)
 const gear=useRef<HTMLButtonElement>(null),nav=useRef<HTMLElement>(null)
 const [left,setLeft]=useState(0)
 useLayoutEffect(()=>{
  const el=nav.current
  if(!el)return
  function reveal(){const focused=document.activeElement?.closest('.navGroup')
   const activeItem=focused&&el!.contains(focused)?focused:el!.querySelector('.current');if(!activeItem)return
   const box=activeItem.getBoundingClientRect(),bounds=el!.getBoundingClientRect()
   if(box.left<bounds.left)el!.scrollLeft+=box.left-bounds.left
   else if(box.right>bounds.right)el!.scrollLeft+=box.right-bounds.right}
  reveal();const observer=new ResizeObserver(reveal);observer.observe(el);return ()=>observer.disconnect()
 },[active])
 useLayoutEffect(()=>{
  if(!expanded||!nav.current)return
  const el=nav.current,button=el.querySelector<HTMLButtonElement>('button[aria-expanded=true]')
  if(!button)return
  function position(){const r=button!.getBoundingClientRect(),bounds=el.getBoundingClientRect()
   if(r.right<=bounds.left||r.left>=bounds.right){setExpanded('');return}
   setLeft(Math.min(Math.max(bounds.left,r.left),window.innerWidth-215))}
  position();el.addEventListener('scroll',position);window.addEventListener('resize',position)
  return ()=>{el.removeEventListener('scroll',position);window.removeEventListener('resize',position)}
 },[expanded])
 const timer=useRef<ReturnType<typeof setTimeout>>()
 const root=useRef<HTMLElement>(null)
 const trigger=useRef<HTMLButtonElement|null>(null)
 function show(group:string){clearTimeout(timer.current);setExpanded(group)}
 useEffect(()=>{
  function dismiss(e:PointerEvent){if(!root.current?.contains(e.target as Node))show('')}
  document.addEventListener('pointerdown',dismiss)
  return ()=>{clearTimeout(timer.current);document.removeEventListener('pointerdown',dismiss)}
 },[])
 function menu(group:string){
  const home=href(group,group==='실습실'?'과거 시뮬레이션':'')
  return <div className="navGroup" key={group}
   onPointerMove={e=>{if(e.pointerType==='mouse'&&(e.movementX||e.movementY))show(group)}}
   onPointerLeave={e=>{if(e.pointerType==='mouse'&&!e.currentTarget.contains(document.activeElement)){clearTimeout(timer.current);const owner=e.currentTarget;timer.current=setTimeout(()=>{if(!owner.contains(document.activeElement))setExpanded(current=>current===group?'':current)},180)}}}
   onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setExpanded(current=>current===group?'':current)}}>
    <button aria-expanded={expanded===group} aria-label={group} className={active===group?'current':''}
     onKeyDown={e=>{if(e.key==='ArrowDown'){e.preventDefault();trigger.current=e.currentTarget;e.currentTarget.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});show(group);const base=e.currentTarget.parentElement;requestAnimationFrame(()=>base?.querySelector('a')?.focus({preventScroll:true}))}}}
     onClick={e=>{trigger.current=e.currentTarget;if(location.hash!==home){location.hash=home;show('');return}show(e.detail===0&&expanded===group?'':group)}}>
     {group}<ChevronDown size={14}/>
    </button>
    {expanded===group&&<div className="drop" style={{left}}><div><MenuLinks group={group} close={()=>show('')}/></div></div>}
   </div>
 }
 return <header className="bar" ref={root} onKeyDown={e=>{if(e.key==='Escape'){const button=(e.target as HTMLElement).closest('.navGroup')?.querySelector('button');show('');(button||trigger.current)?.focus()}}}>
 <a className="logo" href={href()} onClick={()=>show('')}><img className="brandMark" src={brandMark} alt=""/><span>알파 아카데미<small>ALPHA ACADEMY</small></span></a>
 <nav ref={nav} aria-label="주 메뉴"><a className={!active?'current':''} href={href()} onPointerMove={e=>{if(e.movementX||e.movementY)show('')}} onClick={()=>show('')}>홈</a>{['학습실','투자자 탐구','시장 브리핑','실습실'].map(menu)}</nav><div className="tools"><AccountMenu/><ThemeSwitch/><button className="gearSwitch" aria-label="설정" aria-haspopup="dialog" ref={gear} onClick={()=>{show('');setSettingsOpen(true)}}><Settings/></button></div>{settingsOpen&&<SettingsDialog close={()=>{setSettingsOpen(false);gear.current?.focus({preventScroll:true})}}/>}</header>
}

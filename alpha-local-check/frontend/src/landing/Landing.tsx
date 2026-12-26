import {useLayoutEffect,useRef,useState,type CSSProperties} from 'react'
import {createRoot} from 'react-dom/client'
import {gsap} from 'gsap'
import {ScrollTrigger} from 'gsap/ScrollTrigger'
import {ArrowDown,ArrowRight} from 'lucide-react'
import mark from '../assets/brand-violet.svg'
import lineup from './assets/lineup.webp'
import {investors} from '../explore/investors'
import './landing.css'
import {Login} from './Login'
import {Legal} from '../legal/Legal'
import {FeatureShowcase} from './FeatureShowcase'
import {InvestorCarousel} from './InvestorCarousel'
import {AnalysisScenes} from './AnalysisScenes'
import {analysisStory,desktopStory} from './motion'

gsap.registerPlugin(ScrollTrigger)
const nav=[['서비스 소개','intro'],['투자자 소개','investors'],['주요 기능','features'],['이용 방법','journey']]
const thoughts=['주식은 시작하고 싶은데,','무엇부터 배워야 할지 모르겠고,','사람마다 투자 의견은 다르고,','어떤 기준으로 판단해야 할까요?','이제, 나만의 기준을 만들어 보세요.']
const journey=[
 ['투자 성향 진단','성향 진단','맞춤형 학습 방향'],
 ['기초 개념 학습','주식 기초','투자 용어'],
 ['투자자 탐구','투자 철학 학습','페르소나별 판단 기준'],
 ['과거 시뮬레이션','과거 시장 분석','투자 판단 비교'],
 ['투자 실습','가상 매매','포트폴리오 구성'],
 ['복습','투자 노트','4주 뒤 돌아보기']
]
function Brand(){return <a className="lpBrand" href="/" aria-label="알파 아카데미 처음으로"><img src={mark} alt=""/><span>알파 아카데미<small>ALPHA ACADEMY</small></span></a>}
function Header(){
 const [solid,setSolid]=useState(false)
 useLayoutEffect(()=>{const update=()=>setSolid(scrollY>32);update();addEventListener('scroll',update,{passive:true});return()=>removeEventListener('scroll',update)},[])
 return <header className={'lpNav '+(solid?'solid':'')}><Brand/><nav aria-label="랜딩 페이지 메뉴">{nav.map(([name,id])=><a key={id} href={'#'+id}>{name}</a>)}</nav><div className="lpAccount"><a className="lpSmallCta" href="/login">시작하기</a></div></header>
}
function Chart(){return <svg className="lpChart" aria-hidden="true" viewBox="0 0 1200 500" preserveAspectRatio="none"><defs><pattern id="lp-grid" width="80" height="62" patternUnits="userSpaceOnUse"><path d="M80 0H0V62" fill="none" stroke="#a2acbd" opacity=".17"/></pattern></defs><rect width="1200" height="500" fill="url(#lp-grid)"/><path className="lpPlot" d="M-10 475L64 454 104 462 161 410 192 424 257 354 300 368 344 344 394 360 464 300 500 318 559 246 601 270 665 227 715 242 784 178 830 200 906 148 956 169 1010 115 1054 135 1130 75 1210 87" fill="none" stroke="var(--brand)" strokeWidth="2" pathLength="1"/></svg>}
function Lineup({animated=false}:{animated?:boolean}){
 // Each slice refers to the same composition so the relative scale of all six figures is preserved.
 const cuts=[0,17,34,50,66,82,100]
 return <div className="lpLineup" role="img" aria-label="알파 아카데미의 여섯 투자 페르소나">{animated?investors.map((p,i)=><img key={p.name} alt="" src={lineup} fetchPriority="high" width="1552" height="801" style={{clipPath:`inset(0 ${100-cuts[i+1]}% 0 ${cuts[i]}%)`,'--delay':i*.09+'s'} as CSSProperties}/>):<img src={lineup} width="1552" height="801" fetchPriority="high" alt=""/>}</div>
}
function Landing(){
 const root=useRef<HTMLDivElement>(null)
 useLayoutEffect(()=>{
  const el=root.current!
  const mm=gsap.matchMedia()
  mm.add('(prefers-reduced-motion: no-preference)',()=>{
   gsap.fromTo('.lpHeroArt .lpLineup',{y:120,opacity:0},{y:0,opacity:1,duration:1.1,ease:'power3.out',clearProps:'transform,opacity'})
   const lines=Array.from(el.querySelectorAll('.storyLines p'))
   const tl=gsap.timeline({defaults:{ease:'none'},scrollTrigger:{trigger:'#intro',pin:'.storyPin',start:()=> 'top '+el.querySelector('.lpNav')!.clientHeight+'px',end:()=>'+='+Math.min(innerHeight*1.55,1250),scrub:true,invalidateOnRefresh:true}})
   gsap.set(lines.slice(1),{y:60,opacity:0})
   lines.slice(1).forEach((line,i)=>{
    const start=.36+i
    tl.to(lines[i],{y:-60,opacity:0,duration:.64},start).fromTo(line,{y:60,opacity:0},{y:0,opacity:1,duration:.64,immediateRender:false},start)
   })
   tl.to({hold:0},{hold:1,duration:.58})
   analysisStory()
  },el)
  mm.add('(min-width: 801px) and (min-height: 610px) and (prefers-reduced-motion: no-preference)',()=>{
   desktopStory(el)
   const hero=el.querySelector<HTMLElement>('.lpHero')!
   const chart=el.querySelector('.lpChart')
   const move=(e:PointerEvent)=>gsap.to(chart,{x:(e.clientX/innerWidth-.5)*12,rotation:(e.clientY/innerHeight-.5)*.4,duration:.5,overwrite:true})
   hero.addEventListener('pointermove',move)
   return ()=>{hero.removeEventListener('pointermove',move);gsap.killTweensOf(chart)}
  },el)
  let mounted=true
  void document.fonts.ready.then(()=>{if(mounted)ScrollTrigger.refresh()})
  return ()=>{mounted=false;mm.revert()}
 },[])
 return <div className="lp" ref={root}><Header/><main>
 <section className="lpHero"><Chart/><div className="lpHeroInner"><div className="lpHeroCopy"><span className="lpTag">AI 페르소나 주식 교육</span><h1><span>투자의 정답보다,</span><span><em>당신만의 기준을.</em></span></h1><p>6명의 AI 투자 페르소나와 함께 배우는 새로운 주식 공부.</p><div className="lpActions"><a className="lpGold" href="/login">투자 공부 시작하기 <ArrowRight/></a><a className="lpGhost" href="/app">서비스 둘러보기</a></div></div>
 <div className="lpHeroArt"><div className="lpDisc"/><Lineup/><div className="lpCast" aria-hidden="true">{investors.map(p=><span key={p.name}>{p.name}</span>)}</div></div></div>
 <a className="lpDown" href="#intro" aria-label="서비스 소개로 이동"><ArrowDown/></a></section>
 <section id="intro" className="storyIntro"><div className="storyPin"><div className="storyLines">{thoughts.map(t=><p key={t}>{t}</p>)}</div></div></section>
 <InvestorCarousel/>
 <AnalysisScenes investors={investors}/>
 <FeatureShowcase/>
 <section id="journey" className="lpJourney lpFrame"><h2>당신만의 투자 기준을<br/><em>만드는 과정.</em></h2><div className="journeyScroll" tabIndex={0} role="region" aria-label="여섯 가지 학습 영역"><ul className="journeySteps">{journey.map(([title,first,second])=><li key={title}><strong>{title}</strong><span className="detailFirst">{first}</span><span className="detailSecond">{second}</span></li>)}</ul></div></section>
 <section className="lpFinal"><div className="lpFrame"><div><img className="closingMark" src={mark} alt=""/><h2><span>당신의 첫 투자 공부,</span><span><em>알파 아카데미와 함께.</em></span></h2><p>누군가의 투자 판단을 따라 하는 것이 아닌,<br/>나만의 투자 기준을 만들어 보세요.</p><div className="lpActions"><a className="lpGold" href="/login">지금 시작하기 <ArrowRight/></a><a href="/login">이미 계정이 있으신가요? 로그인</a></div></div><Lineup animated/></div></section>
 </main><footer className="lpFooter"><Brand/><small>투자 권유가 아닌 교육·정보 제공 서비스 · <a href="/terms">이용약관</a> · <a href="/privacy">개인정보처리방침</a></small></footer></div>
}
const path=location.pathname.replace(/\/$/,'')
try{document.documentElement.dataset.theme=localStorage.getItem('alpha-theme')==='dark'?'dark':'light'}catch{}
document.documentElement.lang='ko'
document.title=path==='/login'?'로그인 · 알파 아카데미':path==='/terms'?'이용약관 · 알파 아카데미':path==='/privacy'?'개인정보처리방침 · 알파 아카데미':'알파 아카데미 · 당신만의 투자 기준'
if(path==='/signup'){location.replace('/login')}
else createRoot(document.getElementById('root')!).render(path==='/login'?<Login/>:path==='/terms'?<Legal kind="terms"/>:path==='/privacy'?<Legal kind="privacy"/>:<Landing/>)

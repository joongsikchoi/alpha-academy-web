import {gsap} from 'gsap'
import {ScrollTrigger} from 'gsap/ScrollTrigger'

export function desktopStory(root:HTMLElement){
 const select=gsap.utils.selector(root)
 const hero=select('.lpHero')[0]
 gsap.timeline({defaults:{ease:'power2.out'}})
  .from('.lpNav',{y:-12,opacity:0,duration:.3})
  .from('.lpHero h1 span',{y:20,opacity:0,stagger:.14,duration:.48},.16)
  .fromTo('.lpPlot',{strokeDashoffset:1},{strokeDashoffset:0,duration:.85},.4)
  .from('.lpHero .lpActions,.lpDown',{opacity:0,y:7,duration:.34},1.18)
 const heroScroll=gsap.timeline({scrollTrigger:{trigger:hero,start:'top top',end:'bottom top',scrub:true}})
 heroScroll.to('.lpHeroCopy',{y:-65},0).to('.lpChart',{yPercent:17},0)
 const final=gsap.timeline({scrollTrigger:{trigger:'.lpFinal',start:'top 95%',end:'center 70%',scrub:true}})
 final.from('.lpFinal .lpLineup img',{x:(i)=>i<3?-30:30,y:14,opacity:.1,stagger:.07,duration:.5})
  .from('.lpFinal h2 span',{opacity:.2,y:12,stagger:.12},.1)
  .from('.lpFinal .lpGold',{opacity:.25,y:8},.48)
 for(const link of select('.lpNav nav a') as HTMLAnchorElement[]){
  ScrollTrigger.create({trigger:link.hash,start:'top 55%',end:'bottom 55%',onToggle:self=>{
   if(self.isActive)link.setAttribute('aria-current','location');else link.removeAttribute('aria-current')
  }})
 }
}

export function analysisStory(){
 const entry=gsap.timeline({scrollTrigger:{trigger:'.approachScene',start:'top 84%',toggleActions:'play none none reverse'}})
 entry.from('.approachScene header',{y:20,opacity:0,duration:.4})
  .from('.approachPair article',{x:(i)=>i===0?-50:50,opacity:0,duration:.6})
  .from('.approachPeople li',{y:6,opacity:0,duration:.26,stagger:.08})
 const example=gsap.timeline({scrollTrigger:{trigger:'.stockLayout',start:'top 85%',toggleActions:'play none none reverse'}})
 example.from('.stockFigure h3',{opacity:0,duration:.4})
  .fromTo('.stockLine',{strokeDashoffset:1},{strokeDashoffset:0,autoRound:false,duration:1.2,ease:'none'})
  .from('.stockPerspectives',{y:15,opacity:0,duration:.5})
 const details=gsap.timeline({defaults:{duration:.6,ease:'power2.out'},scrollTrigger:{trigger:'.journeySteps',start:'top 85%',toggleActions:'play none none reverse'}})
 details.from('.detailFirst',{y:-18,opacity:0},0).from('.detailSecond',{y:-18,opacity:0},.4)
}

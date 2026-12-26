import {useLayoutEffect,useRef} from 'react'
import {gsap} from 'gsap'
export function useFoldAnimation(open:boolean){
 const body=useRef<HTMLDivElement>(null)
 useLayoutEffect(()=>{
  const tween=gsap.to(body.current,{gridTemplateRows:open?'1fr':'0fr',opacity:open?1:0,duration:matchMedia('(prefers-reduced-motion:reduce)').matches?0:.45,ease:'power2.inOut',overwrite:true})
  return ()=>{tween.kill()}
 },[open])
 return body
}

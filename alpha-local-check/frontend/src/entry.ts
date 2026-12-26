import './typography.css'
const path=location.pathname.replace(/\/$/,'')
if(!path && location.hash.startsWith('#/')){
 location.replace('/app'+location.hash)
}else if(path==='/app'||path.endsWith('/alpha-academy-demo.html')){
 void import('./main')
}else{
 void import('./landing/Landing')
}

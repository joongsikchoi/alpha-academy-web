import {defineConfig} from 'vite'
// 개발: npm run dev → /api/* 를 로컬 백엔드(uvicorn :8000)로 넘긴다. 배포: 같은 Nginx가 /api/ 를 FastAPI로 넘기므로 설정 없음
export default defineConfig({
 server:{proxy:{'/api':{target:process.env.API_TARGET??'http://127.0.0.1:8000',changeOrigin:true,rewrite:p=>p.replace(/^\/api/,'')}}},
 preview:{proxy:{'/api':{target:process.env.API_TARGET??'http://127.0.0.1:8000',changeOrigin:true,rewrite:p=>p.replace(/^\/api/,'')}}}
})

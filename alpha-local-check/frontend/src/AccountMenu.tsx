// 헤더의 로그인 상태 표시·로그아웃
import {useAuth} from './api/hooks'
import {logout} from './api/auth'

export function AccountMenu(){
 const user=useAuth()
 if(!user)return <a className="authLink" href="/login">로그인</a>
 return <span className="authState">{user!=='pending'&&<span className="authName" title={user.nickname}>{user.nickname}님</span>}<button type="button" className="authLink" onClick={logout}>로그아웃</button></span>
}

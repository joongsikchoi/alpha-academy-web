import { useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { reportChapters } from './static-data.json'
import { newsClassification as article } from './interactive-data.json'

const contents = reportChapters.map(({ title, detail }, i) => {
  const [info, question, answer] = detail.split("'")
  return { number: 'ⅠⅡⅢⅣⅤⅥⅦ'[i], title: title.slice(title.indexOf(' ') + 1), info, question, answer }
})
export function Chapters() {
  return (
    <div className="chapterGuide">
      <small>
        <i />
        입문자가 먼저 살펴볼 목차
      </small>
      {contents.map(({ number, title, info, question, answer }, i) => (
        <div key={title} data-first={i < 3}>
          <b>{number}</b>
          <div>
            <strong>{title}</strong>
            <div>
              {info}
              <br />
              <b>{question}</b>
              {answer}
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}

const steps = ['기업 검색', '사업보고서 선택', '재무 목차 선택', '재무제표 확인']
const reports = [
  ['분기보고서 (20X6.09)', '20X6.11.14'],
  ['반기보고서 (20X6.06)', '20X6.08.14'],
  ['사업보고서 (20X5.12)', '20X6.03.20'],
  ['주요사항보고서 (합병결정)', '20X6.01.15'],
]
const statements = [
  ['연결재무상태표', '기업이 가진 재산과 부채'],
  ['연결포괄손익계산서', '기업이 벌어들인 이익'],
  ['연결자본변동표', '자본의 변화'],
  ['연결현금흐름표', '실제 현금의 이동'],
]
const sections = ['요약재무정보', '연결재무제표', '연결재무제표 주석', '재무제표', '재무제표 주석']
export function Dart() {
  const [page, setPage] = useState(0)
  const [name, type] = useState('')
  const [error, warn] = useState('')
  const [chapter, select] = useState(-1)
  const [sub, choose] = useState(-1)
  const [expanded, expand] = useState(false)
  const stage = sub === 1 ? 3 : page
  const heading = useRef<HTMLDivElement>(null)
  function move(to: number) {
    warn('')
    choose(-1)
    if (stage !== 3 || to !== 2) {
      select(-1)
      expand(false)
    }
    setPage(to)
    requestAnimationFrame(() => heading.current?.focus())
  }
  return (
    <section className="exercise dartPractice">
      <ol>
        {steps.map((step, i) => (
          <li key={step} data-past={i < stage} aria-current={stage === i ? 'step' : undefined}>
            <b>{i < stage || stage === 3 ? <Check size={16} /> : i + 1}</b>
            {step}
          </li>
        ))}
      </ol>
      <div className="filings">
        <div className="filingHead" ref={heading} tabIndex={-1}>
          <b>{page === 2 ? '공시서류 열람 · 사업보고서' : '전자공시시스템'}</b>
          <span>DART 구조를 참고한 교육용 모의 화면</span>
        </div>
        {page < 2 ? (
          <>
            <div className="filingMenu">공시서류검색 › 회사별 검색</div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                if (name.trim() === '알파전자') {
                  type(name.trim())
                  move(1)
                } else
                  warn(
                    name.trim() ? '교육용 가상 기업인 알파전자를 입력해 주세요.' : '회사명을 입력해 주세요.',
                  )
              }}
            >
              <input
                aria-label="회사명"
                placeholder="회사명 입력"
                value={name}
                onChange={(e) => {
                  type(e.target.value)
                  warn('')
                  setPage(0)
                }}
              />
              <button type="submit">검색</button>
            </form>
            {page === 1 && (
              <>
                <div className="filingMenu">공시서류검색 목록 · 총 4건</div>
                <div className="filingList">
                  <table>
                    <thead>
                      <tr>
                        <th>번호</th>
                        <th>공시대상회사</th>
                        <th>보고서명</th>
                        <th>접수일자</th>
                      </tr>
                    </thead>
                    <tbody>
                      {reports.map(([title, date], i) => (
                        <tr key={title}>
                          <td>{i + 1}</td>
                          <td>알파전자</td>
                          <td>
                            <button
                              type="button"
                              onClick={() =>
                                i === 2
                                  ? move(2)
                                  : warn('이번 체험에서는 정기공시 중 사업보고서 (20X5.12)를 찾아보세요.')
                              }
                            >
                              {title}
                            </button>
                          </td>
                          <td>{date}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            <div aria-live="polite" className="loss">
              {error}
            </div>
          </>
        ) : (
          <>
            <div className="filingMenu">
              알파전자 {reports[2][0]} · 접수일자: {reports[2][1]}
            </div>
            <div className="reportViewer">
              <div className="reportTree">
                <div className="filingMenu">문서목차</div>
                {contents.map(({ title, number }, i) => (
                  <div key={title}>
                    <button
                      type="button"
                      aria-pressed={chapter === i}
                      aria-expanded={i === 2 ? expanded : undefined}
                      onClick={() => {
                        select(i)
                        choose(-1)
                        expand(i === 2 && !expanded)
                      }}
                    >
                      {number}. {title}
                    </button>
                    {i === 2 && expanded && (
                      <div className="subTree">
                        {sections.map((label, j) => (
                          <button
                            type="button"
                            key={label}
                            aria-pressed={sub === j}
                            onClick={() => choose(j)}
                          >
                            {j + 1}. {label}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
              <div className="reportPage" aria-live="polite">
                {chapter < 0 ? (
                  <>
                    <strong>사업보고서</strong>알파전자 · 20X5.12
                    <p>문서목차에서 연결재무제표를 찾아보세요.</p>
                  </>
                ) : (
                  <>
                    <strong>
                      {contents[chapter].number}. {contents[chapter].title}
                    </strong>
                    {sub < 0 ? (
                      <p>{contents[chapter].info}</p>
                    ) : (
                      <b>
                        {sub + 1}. {sections[sub]}
                      </b>
                    )}
                    {stage === 3 ? (
                      <>
                        {statements.map(([title, desc]) => (
                          <div className="statementRow" key={title}>
                            <b>{title}</b>
                            <br />
                            {desc}
                          </div>
                        ))}
                        <div className="wash">
                          <strong>연결재무제표를 찾았어요!</strong>각 재무제표를 읽는 방법은 코스 4에서 자세히
                          배울 거예요.
                        </div>
                      </>
                    ) : (
                      <p>
                        {chapter === 2
                          ? '하위 목차에서 연결재무제표를 선택해 보세요.'
                          : '재무에 관한 사항을 찾아보세요.'}
                      </p>
                    )}
                  </>
                )}
              </div>
            </div>
          </>
        )}
      </div>
      <div className="dartNav">
        {stage > 0 && (
          <button type="button" className="secondary" onClick={() => move(stage - 1)}>
            이전 단계
          </button>
        )}
        <button
          type="button"
          className="secondary"
          onClick={() => {
            type('')
            move(0)
          }}
        >
          처음부터
        </button>
      </div>
      <small>실제 DART와 연결되지 않는 교육용 모의 화면이에요.</small>
    </section>
  )
}

const news = article.sentences
const options = { fact: '사실', inference: '추론' }

export function Classification() {
  const [answers, set] = useState<Record<number, string>>({})
  const [checked, show] = useState(false)
  const count = Object.keys(answers).length
  const score = news.filter((item, i) => item.answer === answers[i]).length
  return (
    <section className="exercise classification">
      <small>{article.sourceLabel}</small>
      <strong>{article.headline}</strong>
      <small>{article.note}</small>
      {news.map(({ text, answer, explanation }, i) => (
        <fieldset key={text}>
          <legend>
            {i + 1}. {text}
          </legend>
          <div className="segments">
            {Object.entries(options).map(([option, label]) => (
              <button
                key={option}
                type="button"
                aria-pressed={answers[i] === option}
                onClick={() => {
                  set({ ...answers, [i]: option })
                  show(false)
                }}
              >
                {label}
              </button>
            ))}
          </div>
          {checked && (
            <div className="feedback">
              <b>
                {answers[i] === answer ? '정답' : '오답'} ·{' '}
                {answer === 'fact' ? options.fact : options.inference}
              </b>{' '}
              {explanation}
            </div>
          )}
        </fieldset>
      ))}
      <div aria-live="polite">
        {checked ? '정답 ' + score : '분류 완료 ' + count}/{news.length}
      </div>
      <button type="button" className="primary" disabled={count < news.length} onClick={() => show(true)}>
        분류 결과 확인
      </button>
      <button
        type="button"
        className="secondary"
        onClick={() => {
          set({})
          show(false)
        }}
      >
        다시 분류하기
      </button>
    </section>
  )
}

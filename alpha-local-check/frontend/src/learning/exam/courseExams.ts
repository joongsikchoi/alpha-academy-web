import type {Exam} from './model'

export const courseExams:Record<number,Exam> = {
  "2": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c02-A01",
            "order": 1,
            "points": 10,
            "text": "주식과 주주에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "2-1"
            ],
            "explanation": "배당은 의무가 아니다. 이익이 나도 투자에 쓰려고 배당을 주지 않는 회사도 많다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "주식 1주는 회사 소유권의 작은 조각이다"
              },
              {
                "id": "2",
                "text": "회사가 이익을 내면 배당은 반드시 지급해야 하는 의무다"
              },
              {
                "id": "3",
                "text": "회사가 망하면 주식 가치가 0이 될 수 있다"
              },
              {
                "id": "4",
                "text": "주가에는 회사의 가치와 사람들의 기대가 함께 반영된다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c02-A02",
            "order": 2,
            "points": 10,
            "text": "한국거래소 정규장에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-2"
            ],
            "explanation": "일반적인 코스피·코스닥 정규장은 평일 09:00~15:30이며, 가격제한폭은 기준가격 대비 ±30%다. 특별 일정과 예외 종목은 별도 확인한다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "평일 08:00–15:00, 하루 가격 변동 폭 ±15%"
              },
              {
                "id": "2",
                "text": "평일 09:00–18:00, 가격 변동 폭 제한 없음"
              },
              {
                "id": "3",
                "text": "평일 09:00–15:30, 하루 가격 변동 폭은 전일 종가 대비 ±30%"
              },
              {
                "id": "4",
                "text": "평일 09:30–16:00, 하루 가격 변동 폭 ±10%"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c02-A03",
            "order": 3,
            "points": 10,
            "text": "대체거래소에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-2"
            ],
            "explanation": "넥스트레이드는 정규장 시간에도 운영한다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "한국거래소 말고도 주식을 사고팔 수 있는 시장으로, 국내에는 넥스트레이드(NXT)가 있다"
              },
              {
                "id": "2",
                "text": "한국거래소의 다른 이름이다"
              },
              {
                "id": "3",
                "text": "정규장 시간에는 운영하지 않는다"
              },
              {
                "id": "4",
                "text": "해외 주식만 거래하는 시장이다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c02-A04",
            "order": 4,
            "points": 10,
            "text": "프리마켓에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-2"
            ],
            "explanation": "①은 애프터마켓, ③은 시간외종가다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "정규장이 끝난 뒤의 거래 시간이다"
              },
              {
                "id": "2",
                "text": "한국거래소에서만 열린다"
              },
              {
                "id": "3",
                "text": "정해진 한 가격으로만 거래한다"
              },
              {
                "id": "4",
                "text": "정규장이 열리기 전의 거래 시간으로, 지금은 넥스트레이드에서만 열린다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c02-A05",
            "order": 5,
            "points": 10,
            "text": "시간외종가 거래에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-2"
            ],
            "explanation": "한국거래소 기준 장 전 08:30–08:40, 장 후 15:40–16:00.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "정규장 내내 실시간으로 거래하는 방식"
              },
              {
                "id": "2",
                "text": "정해진 한 가격(장 전에는 전날 종가, 장 후에는 그날 종가)으로만 거래하는 짧은 시간"
              },
              {
                "id": "3",
                "text": "밤새 거래하는 시장"
              },
              {
                "id": "4",
                "text": "해외 시장 시간에 맞춰 거래하는 방식"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c02-A06",
            "order": 6,
            "points": 10,
            "text": "코스피와 코스닥에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-3"
            ],
            "explanation": "코스피에는 상대적으로 규모가 큰 기업이 많고, 코스닥에는 성장기업이 많아 변동성이 큰 편이다. 모든 종목에 적용되는 법칙은 아니다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "코스닥이 코스피보다 상장 요건이 더 엄격하다"
              },
              {
                "id": "2",
                "text": "지수는 시장에서 가장 비싼 종목의 가격이다"
              },
              {
                "id": "3",
                "text": "코스피에는 규모가 큰 기업이 많고, 코스닥은 주가 변동이 상대적으로 큰 편이다"
              },
              {
                "id": "4",
                "text": "코스닥에는 대기업만 상장할 수 있다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c02-A07",
            "order": 7,
            "points": 10,
            "text": "증권 계좌에 넣어 둔 현금으로, 주식을 사면 여기서 빠져나가는 돈을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "2-7"
            ],
            "explanation": "예수금은 증권계좌에 있는 현금으로 주식 매수 대금 등에 사용된다. 실제 출금 가능액과는 다를 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "예수금",
              "aliases": []
            },
            "answer": "예수금"
          },
          {
            "id": "c02-A08",
            "order": 8,
            "points": 10,
            "text": "40,000원에 산 주식이 지금 46,000원이다. 수익률은?",
            "type": "short",
            "lessons": [
              "2-6"
            ],
            "explanation": "(46,000 − 40,000) ÷ 40,000",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 15.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "15%"
          },
          {
            "id": "c02-A09",
            "order": 9,
            "points": 10,
            "text": "−20% 손실을 회복하려면 몇 %의 수익이 필요한가?",
            "type": "short",
            "lessons": [
              "2-6"
            ],
            "explanation": "0.2 ÷ (1 − 0.2)",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 25.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "25%"
          },
          {
            "id": "c02-A10",
            "order": 10,
            "points": 10,
            "text": "주가가 정해진 간격으로만 움직일 때, 그 간격을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "2-7"
            ],
            "explanation": "호가 단위는 주문 가격을 제시할 수 있는 최소 가격 간격이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "호가 단위",
              "aliases": [
                "호가단위"
              ]
            },
            "answer": "호가 단위"
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c02-B01",
            "order": 1,
            "points": 10,
            "text": "C사는 주가 20만 원·발행 주식 200만 주, D사는 주가 1만 원·발행 주식 1억 주다. 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-4"
            ],
            "explanation": "C사 20만 × 200만 = 4,000억 원, D사 1만 × 1억 = 1조 원. 1주 가격이 아니라 시가총액으로 비교한다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "D사의 시가총액이 C사의 2.5배다"
              },
              {
                "id": "2",
                "text": "C사가 1주 가격이 20배 비싸므로 회사 규모도 20배 크다"
              },
              {
                "id": "3",
                "text": "두 회사의 규모는 같다"
              },
              {
                "id": "4",
                "text": "1주 가격이 같아지기 전에는 규모를 비교할 수 없다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c02-B02",
            "order": 2,
            "points": 10,
            "text": "가상 매매에서 주문이 체결되지 않고 \"대기\"로 남는 직접적인 이유로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "2-5"
            ],
            "explanation": "지정가 매도·매수 주문은 해당 가격 조건을 충족하는 상대 주문이 있어야 체결된다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "시장가 주문을 냈기 때문에"
              },
              {
                "id": "2",
                "text": "정규장 시간에 주문을 냈기 때문에"
              },
              {
                "id": "3",
                "text": "시가총액이 작은 종목이라서"
              },
              {
                "id": "4",
                "text": "지정가 주문을 냈는데 그 가격에 맞는 상대가 없어서"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c02-B03",
            "order": 3,
            "points": 10,
            "text": "시장가 주문과 지정가 주문에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-5"
            ],
            "explanation": "시장가 주문은 가격보다 체결을 우선하며, 지정가 주문은 정한 가격 또는 더 유리한 가격으로 체결되기를 기다린다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "시장가 주문은 원하는 가격을 정하고 기다린다"
              },
              {
                "id": "2",
                "text": "시장가 주문은 가격보다 체결을 우선하고, 지정가 주문은 원하는 가격을 정하고 기다린다"
              },
              {
                "id": "3",
                "text": "지정가 주문은 항상 바로 체결된다"
              },
              {
                "id": "4",
                "text": "두 주문은 체결 방식이 같다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c02-B04",
            "order": 4,
            "points": 10,
            "text": "100만 원이 +50% 오른 뒤 −50% 떨어졌다. 결과로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-6"
            ],
            "explanation": "100만 → 150만 → 75만 원.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "100만 원으로 제자리다"
              },
              {
                "id": "2",
                "text": "125만 원이 된다"
              },
              {
                "id": "3",
                "text": "75만 원이 되어 처음보다 25% 손실이다"
              },
              {
                "id": "4",
                "text": "50만 원이 된다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c02-B05",
            "order": 5,
            "points": 10,
            "text": "월요일에 주식을 팔았다. 결제가 끝나 판 돈을 출금할 수 있게 되는 날은? (공휴일 없음)",
            "type": "choice",
            "lessons": [
              "2-7"
            ],
            "explanation": "결제는 2영업일 뒤(T+2)다. 판 돈이 계좌에 보여도 바로 출금되지는 않는다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "월요일 당일"
              },
              {
                "id": "2",
                "text": "화요일"
              },
              {
                "id": "3",
                "text": "수요일"
              },
              {
                "id": "4",
                "text": "다음 주 월요일"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c02-B06",
            "order": 6,
            "points": 10,
            "text": "증권거래세에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "2-7"
            ],
            "explanation": "③은 배당소득세다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "주식을 살 때만 낸다"
              },
              {
                "id": "2",
                "text": "이익이 났을 때만 낸다"
              },
              {
                "id": "3",
                "text": "배당을 받을 때 미리 떼고 주는 세금이다"
              },
              {
                "id": "4",
                "text": "주식을 팔 때만 내고, 이익이든 손실이든 판 금액에 붙는다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c02-B07",
            "order": 7,
            "points": 10,
            "text": "−30% 손실을 회복하려면 몇 %의 수익이 필요한가? (소수점 첫째 자리)",
            "type": "short",
            "lessons": [
              "2-6"
            ],
            "explanation": "0.3 ÷ (1 − 0.3) ≈ 0.429",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 42.9,
              "unit": "%",
              "allowBareNumber": true,
              "precision": 1
            },
            "answer": "42.9%"
          },
          {
            "id": "c02-B08",
            "order": 8,
            "points": 10,
            "text": "위 목록을 보고 빈칸을 채우시오.\n(1) 시가총액이 가장 큰 종목과 그 시가총액\n(2) 1주 가격이 가장 비싼 종목의 시가총액 순위(네 종목 중 몇 위)",
            "type": "multi",
            "lessons": [
              "2-4"
            ],
            "explanation": "시가총액은 엡실론전자 3조, 제타건설 1조 6,000억, 에타소프트 9,000억, 델타바이오 6,000억. 1주 가격이 가장 비싼 델타바이오가 4위다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q2_관심종목.png",
            "fields": [
              {
                "id": "1a",
                "sourcePart": 1,
                "label": "시가총액이 가장 큰 종목",
                "answer": "엡실론전자",
                "grading": {
                  "kind": "text",
                  "expected": "엡실론전자",
                  "aliases": []
                }
              },
              {
                "id": "1b",
                "sourcePart": 1,
                "label": "그 시가총액",
                "answer": "3조 원",
                "grading": {
                  "kind": "number",
                  "expected": 3.0,
                  "unit": "조원",
                  "scaleToWon": 1000000000000,
                  "expectedWon": 3000000000000.0,
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "1주 가격이 가장 비싼 종목의 시가총액 순위(네 종목 중 몇 위)",
                "answer": "4위",
                "grading": {
                  "kind": "number",
                  "expected": 4.0,
                  "unit": "위",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 목록을 보고 빈칸을 채우시오."
          },
          {
            "id": "c02-B09",
            "order": 9,
            "points": 10,
            "text": "위 목록을 보고 빈칸을 채우시오.\n(1) 제타건설의 수익률\n(2) 제타건설이 산 가격으로 돌아오려면 지금 가격에서 올라야 하는 비율\n(3) 델타바이오가 산 가격으로 돌아오려면 지금 가격에서 올라야 하는 비율",
            "type": "multi",
            "lessons": [
              "2-6"
            ],
            "explanation": "8,000원 → 16,000원, 120,000원 → 150,000원.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q2_관심종목.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "제타건설의 수익률",
                "answer": "−50%",
                "grading": {
                  "kind": "number",
                  "expected": -50.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "제타건설이 산 가격으로 돌아오려면 지금 가격에서 올라야 하는 비율",
                "answer": "+100%",
                "grading": {
                  "kind": "number",
                  "expected": 100.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "델타바이오가 산 가격으로 돌아오려면 지금 가격에서 올라야 하는 비율",
                "answer": "+25%",
                "grading": {
                  "kind": "number",
                  "expected": 25.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 목록을 보고 빈칸을 채우시오."
          },
          {
            "id": "c02-B10",
            "order": 10,
            "points": 10,
            "text": "위 목록을 보고 빈칸을 채우시오.\n(1) 에타소프트를 45,000원에 지정가로 팔려고 했는데, 사려는 사람이 낸 가장 높은 가격이 44,950원이라면 이 주문의 상태\n(2) 델타바이오와 에타소프트가 상장된 시장의 이름",
            "type": "multi",
            "lessons": [
              "2-3",
              "2-5"
            ],
            "explanation": "지정가 주문은 그 가격에 맞는 상대가 있어야 체결된다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q2_관심종목.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "에타소프트를 45,000원에 지정가로 팔려고 했는데, 사려는 사람이 낸 가장 높은 가격이 44,950원이라면 이 주문의 상태",
                "answer": "대기",
                "grading": {
                  "kind": "text",
                  "expected": "대기",
                  "aliases": [
                    "미체결",
                    "주문 대기",
                    "체결 대기"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "델타바이오와 에타소프트가 상장된 시장의 이름",
                "answer": "코스닥",
                "grading": {
                  "kind": "text",
                  "expected": "코스닥",
                  "aliases": [
                    "KOSDAQ"
                  ]
                }
              }
            ],
            "stem": "위 목록을 보고 빈칸을 채우시오."
          }
        ]
      }
    ]
  },
  "3": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c03-A01",
            "order": 1,
            "points": 10,
            "text": "공시에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "3-1"
            ],
            "explanation": "대부분 DART에 올라오고, 거래소 공시는 KIND에서도 볼 수 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "언론사가 기업에 대해 쓴 기사를 모아 둔 것이다"
              },
              {
                "id": "2",
                "text": "증권사가 투자자에게 추천 종목을 알리는 것이다"
              },
              {
                "id": "3",
                "text": "상장 기업이 투자자에게 알려야 하는 정보를 공식적으로 공개하는 것이다"
              },
              {
                "id": "4",
                "text": "상장 기업만 볼 수 있는 내부 자료다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c03-A02",
            "order": 2,
            "points": 10,
            "text": "다음 중 정기 공시가 아닌 것은?",
            "type": "choice",
            "lessons": [
              "3-1"
            ],
            "explanation": "주요사항보고서(유상증자, 합병 등)는 수시 공시다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "사업보고서"
              },
              {
                "id": "2",
                "text": "주요사항보고서"
              },
              {
                "id": "3",
                "text": "반기보고서"
              },
              {
                "id": "4",
                "text": "분기보고서"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c03-A03",
            "order": 3,
            "points": 10,
            "text": "최대주주와 주주 현황을 보려면 사업보고서의 어디를 봐야 하는가?",
            "type": "choice",
            "lessons": [
              "3-2"
            ],
            "explanation": "사업보고서 VII. 주주에 관한 사항에서 최대주주 및 주주 현황을 확인한다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "VII. 주주에 관한 사항"
              },
              {
                "id": "2",
                "text": "I. 회사의 개요"
              },
              {
                "id": "3",
                "text": "II. 사업의 내용"
              },
              {
                "id": "4",
                "text": "III. 재무에 관한 사항"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c03-A04",
            "order": 4,
            "points": 10,
            "text": "회사가 무엇을 팔고 어디서 돈을 버는지 알고 싶을 때 사업보고서에서 먼저 볼 곳은?",
            "type": "choice",
            "lessons": [
              "3-2"
            ],
            "explanation": "II에는 설비·투자 현황도 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "I. 회사의 개요"
              },
              {
                "id": "2",
                "text": "III. 재무에 관한 사항"
              },
              {
                "id": "3",
                "text": "II. 사업의 내용"
              },
              {
                "id": "4",
                "text": "감사인의 감사의견"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c03-A05",
            "order": 5,
            "points": 10,
            "text": "사업보고서 \"I. 회사의 개요\"에서 볼 수 있는 내용이 아닌 것은?",
            "type": "choice",
            "lessons": [
              "3-2"
            ],
            "explanation": "현금흐름표는 III. 재무에 관한 사항에 있다. I에는 연혁, 자본금 변동, 발행한 주식 수, 정관이 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "연혁"
              },
              {
                "id": "2",
                "text": "자본금 변동"
              },
              {
                "id": "3",
                "text": "발행한 주식 수"
              },
              {
                "id": "4",
                "text": "연결현금흐름표"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c03-A06",
            "order": 6,
            "points": 10,
            "text": "DART에서 \"III. 재무에 관한 사항 → 연결재무제표\"를 열면 나오는 표가 아닌 것은?",
            "type": "choice",
            "lessons": [
              "3-2",
              "3-3"
            ],
            "explanation": "연결재무상태표, 연결손익계산서, 연결자본변동표, 연결현금흐름표가 차례로 나온다. 주주 현황은 VII에 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "연결재무상태표"
              },
              {
                "id": "2",
                "text": "주주 현황표"
              },
              {
                "id": "3",
                "text": "연결자본변동표"
              },
              {
                "id": "4",
                "text": "연결현금흐름표"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c03-A07",
            "order": 7,
            "points": 10,
            "text": "금융감독원 전자공시시스템의 영문 약칭은?",
            "type": "short",
            "lessons": [
              "3-1"
            ],
            "explanation": "DART는 금융감독원의 전자공시시스템이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "DART",
              "aliases": []
            },
            "answer": "DART"
          },
          {
            "id": "c03-A08",
            "order": 8,
            "points": 10,
            "text": "거래소 공시를 볼 수 있는 한국거래소의 공시 사이트 이름은?",
            "type": "short",
            "lessons": [
              "3-1"
            ],
            "explanation": "KIND는 한국거래소의 기업공시채널이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "KIND",
              "aliases": []
            },
            "answer": "KIND"
          },
          {
            "id": "c03-A09",
            "order": 9,
            "points": 10,
            "text": "분기·반기보고서는 원칙적으로 분기·반기가 끝난 뒤 며칠 안에 내는가?",
            "type": "short",
            "lessons": [
              "3-5"
            ],
            "explanation": "분기·반기보고서의 일반적인 제출 기한은 해당 기간 종료 후 45일이다. 일부 연결공시에는 예외가 있다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "number",
              "expected": 45.0,
              "unit": "일",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "45일"
          },
          {
            "id": "c03-A10",
            "order": 10,
            "points": 10,
            "text": "결과를 안 뒤에 \"그때도 뻔했다\"고 느끼는 착각을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "3-6"
            ],
            "explanation": "사후 확증 편향은 결과를 알게 된 뒤 그 결과를 미리 알 수 있었던 것처럼 느끼는 경향이다. 사후판단 편향이라고도 한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "사후 확증 편향",
              "aliases": [
                "사후판단 편향",
                "사후 편향",
                "사후확신 편향",
                "hindsight bias"
              ]
            },
            "answer": "사후 확증 편향"
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c03-B01",
            "order": 1,
            "points": 10,
            "text": "다음 중 \"추론\"에 해당하는 것은?",
            "type": "choice",
            "lessons": [
              "3-6"
            ],
            "explanation": "나머지는 공시·숫자로 확인되는 사실이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "C사의 작년 영업이익은 1,000억 원이다(사업보고서 기준)"
              },
              {
                "id": "2",
                "text": "C사는 지난달 유상증자를 결정했다고 공시했다"
              },
              {
                "id": "3",
                "text": "C사의 20X5년 매출액은 5,000억 원이다(사업보고서 기준)"
              },
              {
                "id": "4",
                "text": "C사는 기술력이 뛰어나 내년에 이익이 늘 것이다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c03-B02",
            "order": 2,
            "points": 10,
            "text": "증권 앱의 요약 숫자와 공시 원문의 관계로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "3-3"
            ],
            "explanation": "앱은 공시 수치를 요약·가공할 수 있으므로 기준 기간과 정확한 수치는 공시 원문에서 확인한다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "앱 숫자는 가공된 숫자라, 정확한 값은 공시 원문으로 확인한다"
              },
              {
                "id": "2",
                "text": "앱 숫자가 원문보다 항상 정확하다"
              },
              {
                "id": "3",
                "text": "공시 원문에는 재무 숫자가 없다"
              },
              {
                "id": "4",
                "text": "앱 숫자와 원문은 항상 같으므로 원문을 볼 필요가 없다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c03-B03",
            "order": 3,
            "points": 10,
            "text": "미국 13F에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "3-4"
            ],
            "explanation": "미국 밖의 운용사도 해당된다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "미국 상장 주식 등을 1억 달러어치 이상 운용하는 기관이 분기마다 보고한다"
              },
              {
                "id": "2",
                "text": "미국에 본사가 있는 운용사만 제출한다"
              },
              {
                "id": "3",
                "text": "분기가 끝난 뒤 45일 안에 제출한다"
              },
              {
                "id": "4",
                "text": "공개될 때는 이미 최대 45일 전의 정보다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c03-B04",
            "order": 4,
            "points": 10,
            "text": "13F에 나오는 정보로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "3-4"
            ],
            "explanation": "공매도나 현금 비중은 나오지 않는다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "공매도 포지션"
              },
              {
                "id": "2",
                "text": "현금 비중"
              },
              {
                "id": "3",
                "text": "매수한 이유"
              },
              {
                "id": "4",
                "text": "사서 들고 있는 주식(롱)"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c03-B05",
            "order": 5,
            "points": 10,
            "text": "공매도의 뜻으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "3-4"
            ],
            "explanation": "공매도는 일반적으로 주식을 빌려 먼저 팔고 나중에 사서 갚는 거래다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "주식을 빌려서 먼저 파는 것"
              },
              {
                "id": "2",
                "text": "주가가 오를 때 사는 것"
              },
              {
                "id": "3",
                "text": "시간외에 파는 것"
              },
              {
                "id": "4",
                "text": "정해진 가격에 파는 것"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c03-B06",
            "order": 6,
            "points": 10,
            "text": "12월 31일에 사업연도가 끝나는 회사의 사업보고서에 대해 옳은 것은?",
            "type": "choice",
            "lessons": [
              "3-5"
            ],
            "explanation": "45일은 분기·반기보고서의 기한이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "기준일과 공시일이 같다"
              },
              {
                "id": "2",
                "text": "기준일은 공시한 날이다"
              },
              {
                "id": "3",
                "text": "기준일은 12월 31일이고, 원칙적으로 사업연도가 끝난 뒤 45일 안에 낸다"
              },
              {
                "id": "4",
                "text": "기준일은 12월 31일이고, 원칙적으로 사업연도가 끝난 뒤 90일 안에 낸다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c03-B07",
            "order": 7,
            "points": 10,
            "text": "사업보고서에서 재무제표가 있는 목차의 번호와 이름은?",
            "type": "short",
            "lessons": [
              "3-2",
              "3-3"
            ],
            "explanation": "사업보고서 III. 재무에 관한 사항에서 재무제표 및 주석을 확인할 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "III. 재무에 관한 사항",
              "aliases": [
                "Ⅲ. 재무에 관한 사항",
                "III 재무에 관한 사항",
                "3. 재무에 관한 사항",
                "3 재무에 관한 사항"
              ]
            },
            "answer": "III. 재무에 관한 사항"
          },
          {
            "id": "c03-B08",
            "order": 8,
            "points": 10,
            "text": "위 공시 목록을 보고 빈칸을 채우시오.\n(1) 수시 공시의 번호\n(2) 정기 공시의 개수",
            "type": "multi",
            "lessons": [
              "3-1"
            ],
            "explanation": "2번은 주요사항보고서이고, 나머지 넷은 사업·반기·분기보고서다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q3_공시목록.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "수시 공시의 번호",
                "answer": "2번",
                "grading": {
                  "kind": "number",
                  "expected": 2.0,
                  "unit": "번",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "정기 공시의 개수",
                "answer": "4개",
                "grading": {
                  "kind": "number",
                  "expected": 4.0,
                  "unit": "개",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 공시 목록을 보고 빈칸을 채우시오."
          },
          {
            "id": "c03-B09",
            "order": 9,
            "points": 10,
            "text": "과거 시뮬레이션에서 20X6년 5월 1일 시점에 볼 수 있는 가장 최근 실적 보고서에 대해, 위 공시 목록을 보고 빈칸을 채우시오. (표의 접수일자가 공시일이다)\n(1) 보고서 이름\n(2) 그 보고서의 기준일",
            "type": "multi",
            "lessons": [
              "3-5"
            ],
            "explanation": "20X6.03.20에 접수돼 5월 1일에는 공개돼 있다. 1분기 보고서는 5월 14일에 접수됐다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q3_공시목록.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "보고서 이름",
                "answer": "사업보고서 (20X5.12)",
                "grading": {
                  "kind": "text",
                  "expected": "사업보고서 (20X5.12)",
                  "aliases": [
                    "사업보고서",
                    "20X5년 사업보고서",
                    "사업보고서 20X5.12"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "그 보고서의 기준일",
                "answer": "20X5년 12월 31일",
                "grading": {
                  "kind": "text",
                  "expected": "20X5년 12월 31일",
                  "aliases": [
                    "20X5.12.31",
                    "20X5-12-31",
                    "20X5/12/31"
                  ]
                }
              }
            ],
            "stem": "과거 시뮬레이션에서 20X6년 5월 1일 시점에 볼 수 있는 가장 최근 실적 보고서에 대해, 위 공시 목록을 보고 빈칸을 채우시오. (표의 접수일자가 공시일이다)"
          },
          {
            "id": "c03-B10",
            "order": 10,
            "points": 10,
            "text": "위 공시 목록을 보고 빈칸을 채우시오. (표의 접수일자가 공시일이다)\n(1) 20X6년 1분기(3월 31일 기준) 실적을 처음 볼 수 있는 날짜\n(2) 이 실적을 20X6년 4월의 판단에 썼다면, 기준일과 공시일 중 어느 날짜를 기준으로 정보를 본 것인가",
            "type": "multi",
            "lessons": [
              "3-5"
            ],
            "explanation": "4월에는 아무도 알 수 없던 정보다. 과거는 공시일 기준으로 봐야 한다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q3_공시목록.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "20X6년 1분기(3월 31일 기준) 실적을 처음 볼 수 있는 날짜",
                "answer": "20X6년 5월 14일",
                "grading": {
                  "kind": "text",
                  "expected": "20X6년 5월 14일",
                  "aliases": [
                    "20X6.05.14",
                    "20X6.5.14",
                    "20X6-05-14",
                    "20X6/05/14",
                    "20X6년 05월 14일"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "이 실적을 20X6년 4월의 판단에 썼다면, 기준일과 공시일 중 어느 날짜를 기준으로 정보를 본 것인가",
                "answer": "기준일",
                "grading": {
                  "kind": "text",
                  "expected": "기준일",
                  "aliases": [
                    "실적 기준일",
                    "보고서 기준일"
                  ]
                }
              }
            ],
            "stem": "위 공시 목록을 보고 빈칸을 채우시오. (표의 접수일자가 공시일이다)"
          }
        ]
      }
    ]
  },
  "4": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c04-A01",
            "order": 1,
            "points": 10,
            "text": "재무제표의 구성으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "4-1"
            ],
            "explanation": "처음에는 재무상태표, 손익계산서, 현금흐름표 세 가지부터 읽는다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "재무상태표와 손익계산서 두 가지"
              },
              {
                "id": "2",
                "text": "재무상태표, 손익계산서, 자본변동표, 현금흐름표 네 가지와 주석"
              },
              {
                "id": "3",
                "text": "손익계산서와 감사의견"
              },
              {
                "id": "4",
                "text": "사업의 내용과 재무상태표"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c04-A02",
            "order": 2,
            "points": 10,
            "text": "자본변동표가 보여주는 것은?",
            "type": "choice",
            "lessons": [
              "4-1"
            ],
            "explanation": "자본변동표는 일정 기간 배당, 증자, 이익 등으로 자본이 어떻게 변했는지 나타낸다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "매출과 비용"
              },
              {
                "id": "2",
                "text": "1년 안에 갚을 빚"
              },
              {
                "id": "3",
                "text": "설비 투자 계획"
              },
              {
                "id": "4",
                "text": "배당·증자처럼 주주 몫이 어떻게 바뀌었는지"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c04-A03",
            "order": 3,
            "points": 10,
            "text": "연결 재무제표에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "4-1"
            ],
            "explanation": "회사 하나만의 숫자는 별도 재무제표다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "자회사까지 합친 숫자로, 보통 이 기준으로 본다"
              },
              {
                "id": "2",
                "text": "회사 하나만의 숫자다"
              },
              {
                "id": "3",
                "text": "분기보고서에만 들어 있다"
              },
              {
                "id": "4",
                "text": "증권사가 추정한 숫자다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c04-A04",
            "order": 4,
            "points": 10,
            "text": "재무상태표에 항상 성립하는 관계는?",
            "type": "choice",
            "lessons": [
              "4-2"
            ],
            "explanation": "기업의 자산은 채권자의 몫인 부채와 주주의 몫인 자본으로 구성된다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "자산 = 부채 − 자본"
              },
              {
                "id": "2",
                "text": "자본 = 자산 + 부채"
              },
              {
                "id": "3",
                "text": "자산 = 부채 + 자본"
              },
              {
                "id": "4",
                "text": "부채 = 자산 + 자본"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c04-A05",
            "order": 5,
            "points": 10,
            "text": "유동비율이 보여주는 것은?",
            "type": "choice",
            "lessons": [
              "4-2"
            ],
            "explanation": "④는 부채비율이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "본업으로 번 돈의 크기"
              },
              {
                "id": "2",
                "text": "1년 안에 갚을 빚을 감당할 수 있는지"
              },
              {
                "id": "3",
                "text": "팔아서 얼마나 남기는지"
              },
              {
                "id": "4",
                "text": "빚에 의존하는 정도"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c04-A06",
            "order": 6,
            "points": 10,
            "text": "손익계산서에서 \"본업으로 번 돈\"을 나타내는 항목은?",
            "type": "choice",
            "lessons": [
              "4-3"
            ],
            "explanation": "영업이익 = 매출총이익 − 판매비와 관리비.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "매출액"
              },
              {
                "id": "2",
                "text": "매출총이익"
              },
              {
                "id": "3",
                "text": "영업이익"
              },
              {
                "id": "4",
                "text": "당기순이익"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c04-A07",
            "order": 7,
            "points": 10,
            "text": "공장·설비·소프트웨어처럼 여러 해 동안 쓸 자산을 사거나 늘리는 데 쓴 돈을 영어 약어로 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "4-5"
            ],
            "explanation": "CAPEX는 여러 기간에 사용할 자산의 취득·확충에 투입하는 자본적 지출이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "CAPEX",
              "aliases": [
                "Capital Expenditure",
                "Capital Expenditures"
              ]
            },
            "answer": "CAPEX"
          },
          {
            "id": "c04-A08",
            "order": 8,
            "points": 10,
            "text": "7번의 돈을 먼저 자산으로 잡은 뒤 여러 해에 나눠 처리하는 비용을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "4-5"
            ],
            "explanation": "자산의 취득원가를 사용 기간에 걸쳐 비용으로 나누어 인식한다. 유형자산은 감가상각, 무형자산은 상각이라고도 한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "감가상각비",
              "aliases": [
                "감가상각",
                "상각비",
                "무형자산상각비"
              ]
            },
            "answer": "감가상각비"
          },
          {
            "id": "c04-A09",
            "order": 9,
            "points": 10,
            "text": "위 재무상태표를 보고 빈칸을 채우시오.\n(1) 제 11 기 부채비율 (2) 제 12 기 부채비율\n(3) 제 11 기 유동비율 (4) 제 12 기 유동비율",
            "type": "multi",
            "lessons": [
              "4-2"
            ],
            "explanation": "140,000 ÷ 140,000, 180,000 ÷ 120,000, 80,000 ÷ 50,000, 60,000 ÷ 75,000",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q4b_재무상태표.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "제 11 기 부채비율",
                "answer": "100%",
                "grading": {
                  "kind": "number",
                  "expected": 100.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "제 12 기 부채비율",
                "answer": "150%",
                "grading": {
                  "kind": "number",
                  "expected": 150.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "제 11 기 유동비율",
                "answer": "160%",
                "grading": {
                  "kind": "number",
                  "expected": 160.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "4",
                "sourcePart": 4,
                "label": "제 12 기 유동비율",
                "answer": "80%",
                "grading": {
                  "kind": "number",
                  "expected": 80.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 재무상태표를 보고 빈칸을 채우시오."
          },
          {
            "id": "c04-A10",
            "order": 10,
            "points": 10,
            "text": "위 손익계산서를 보고 빈칸을 채우시오.\n(1) 제 7 기 영업이익률 (2) 제 6 기 영업이익률\n(3) 제 7 기 영업이익은 제 6 기와 비교해 늘었는가, 줄었는가, 같은가\n(4) 제 7 기 당기순이익을 크게 늘린 것은 본업에서 번 이익과 일회성 이익 중 어느 쪽인가",
            "type": "multi",
            "lessons": [
              "4-3",
              "4-6"
            ],
            "explanation": "본업에서 번 이익(영업이익)은 두 해 모두 50,000이다. 주석의 공장 부지 매각 이익이 순이익을 부풀렸다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q4a_손익계산서.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "제 7 기 영업이익률",
                "answer": "10%",
                "grading": {
                  "kind": "number",
                  "expected": 10.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "제 6 기 영업이익률",
                "answer": "12.5%",
                "grading": {
                  "kind": "number",
                  "expected": 12.5,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "제 7 기 영업이익은 제 6 기와 비교해 늘었는가, 줄었는가, 같은가",
                "answer": "같다",
                "grading": {
                  "kind": "text",
                  "expected": "같다",
                  "aliases": [
                    "동일",
                    "같음",
                    "동일하다",
                    "변화 없음"
                  ]
                }
              },
              {
                "id": "4",
                "sourcePart": 4,
                "label": "제 7 기 당기순이익을 크게 늘린 것은 본업에서 번 이익과 일회성 이익 중 어느 쪽인가",
                "answer": "일회성 이익",
                "grading": {
                  "kind": "text",
                  "expected": "일회성 이익",
                  "aliases": [
                    "일회성 수익",
                    "일회성 이익"
                  ]
                }
              }
            ],
            "stem": "위 손익계산서를 보고 빈칸을 채우시오."
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c04-B01",
            "order": 1,
            "points": 10,
            "text": "다음 중 영업외 손익의 예가 아닌 것은?",
            "type": "choice",
            "lessons": [
              "4-3"
            ],
            "explanation": "제품 판매로 들어온 돈은 매출액(본업)이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "예금 이자 수익"
              },
              {
                "id": "2",
                "text": "환율이 바뀌어 생긴 환차손"
              },
              {
                "id": "3",
                "text": "제품을 팔아 들어온 돈"
              },
              {
                "id": "4",
                "text": "다른 회사 지분에서 생긴 손익"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c04-B02",
            "order": 2,
            "points": 10,
            "text": "당기순이익에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "4-3",
              "4-4"
            ],
            "explanation": "순이익은 발생주의 기준의 최종 이익이므로 외상 매출이나 비현금 비용 때문에 현금 유입과 달라질 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "최종적으로 남은 이익이며, 실제로 들어온 현금과는 다를 수 있다"
              },
              {
                "id": "2",
                "text": "실제로 들어온 현금과 항상 같다"
              },
              {
                "id": "3",
                "text": "본업으로 번 돈만 나타낸다"
              },
              {
                "id": "4",
                "text": "법인세를 빼기 전의 이익이다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c04-B03",
            "order": 3,
            "points": 10,
            "text": "현금흐름표에서 주의 신호로 볼 수 있는 경우는?",
            "type": "choice",
            "lessons": [
              "4-4"
            ],
            "explanation": "장부상 이익과 실제 현금은 다를 수 있다(외상 매출 등).",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "투자활동 현금흐름이 마이너스다"
              },
              {
                "id": "2",
                "text": "재무활동 현금흐름에 배당 지급이 있다"
              },
              {
                "id": "3",
                "text": "영업활동 현금흐름이 꾸준히 플러스다"
              },
              {
                "id": "4",
                "text": "이익은 나는데 영업활동 현금흐름이 계속 마이너스다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c04-B04",
            "order": 4,
            "points": 10,
            "text": "설비나 다른 회사에 투자한 돈이 나타나며, 보통 마이너스로 표시되는 현금흐름은?",
            "type": "choice",
            "lessons": [
              "4-4"
            ],
            "explanation": "설비 취득이나 다른 기업에 대한 투자 등은 투자활동 현금흐름에 나타난다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "영업활동 현금흐름"
              },
              {
                "id": "2",
                "text": "투자활동 현금흐름"
              },
              {
                "id": "3",
                "text": "재무활동 현금흐름"
              },
              {
                "id": "4",
                "text": "기말 현금"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c04-B05",
            "order": 5,
            "points": 10,
            "text": "어느 해에 CAPEX를 크게 썼을 때 이익에 미치는 영향으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "4-5"
            ],
            "explanation": "쓴 해에 바로 비용이 되는 것은 운영비(OPEX)다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "쓴 금액만큼 그해 이익이 바로 줄어든다"
              },
              {
                "id": "2",
                "text": "이익에는 영향을 주지 않는다"
              },
              {
                "id": "3",
                "text": "그해 이익은 크게 줄지 않을 수 있고, 다음 해부터 감가상각비가 이익을 깎는다"
              },
              {
                "id": "4",
                "text": "그해 매출이 그만큼 늘어난다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c04-B06",
            "order": 6,
            "points": 10,
            "text": "비교 대상으로 적절하지 않은 것은?",
            "type": "choice",
            "lessons": [
              "4-2",
              "4-6"
            ],
            "explanation": "업종마다 적정 부채비율이 다르다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "은행과 IT 기업의 부채비율"
              },
              {
                "id": "2",
                "text": "같은 회사의 5년간 영업이익률"
              },
              {
                "id": "3",
                "text": "반도체 기업끼리의 CAPEX ÷ 매출"
              },
              {
                "id": "4",
                "text": "같은 업종 두 회사의 영업활동 현금흐름 추세"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c04-B07",
            "order": 7,
            "points": 10,
            "text": "가상 회사 D사의 매출액 2,000억, 매출원가 1,200억, 판매비와 관리비 500억이다. 영업이익률은?",
            "type": "short",
            "lessons": [
              "4-3"
            ],
            "explanation": "매출총이익 800억 − 판관비 500억 = 300억, 300 ÷ 2,000",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 15.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "15%"
          },
          {
            "id": "c04-B08",
            "order": 8,
            "points": 10,
            "text": "가상 회사 E사의 자산 1,500억, 자본 600억이다. 부채비율은?",
            "type": "short",
            "lessons": [
              "4-2"
            ],
            "explanation": "부채 900억 ÷ 자본 600억",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 150.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "150%"
          },
          {
            "id": "c04-B09",
            "order": 9,
            "points": 10,
            "text": "가상 회사 F사의 영업활동 현금흐름 800억, 유형자산의 취득 (500억), 무형자산의 취득 (100억)이다. FCF는?",
            "type": "short",
            "lessons": [
              "4-5"
            ],
            "explanation": "CAPEX 600억, FCF = 800 − 600",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 200.0,
              "unit": "억원",
              "scaleToWon": 100000000,
              "expectedWon": 20000000000.0,
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "200억"
          },
          {
            "id": "c04-B10",
            "order": 10,
            "points": 10,
            "text": "위 현금흐름표를 보고 빈칸을 채우시오. (단위: 백만원)\n(1) 제 7 기 CAPEX (2) 제 7 기 FCF (3) 제 5 기 FCF\n(4) 제 5·6·7 기 중 영업활동현금흐름이 플러스인 기\n(5) 제 6·7 기에 모자란 현금은 영업·투자·재무활동 중 어느 활동의 현금흐름으로 메워졌는가",
            "type": "multi",
            "lessons": [
              "4-4",
              "4-5"
            ],
            "explanation": "CAPEX = 유형 24,000 + 무형 1,000, FCF = 영업활동현금흐름 − CAPEX. 제 6·7 기는 돈을 빌려 모자란 현금을 메웠다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q4c_현금흐름표.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "제 7 기 CAPEX",
                "answer": "25,000",
                "grading": {
                  "kind": "number",
                  "expected": 25000.0,
                  "unit": "백만원",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "제 7 기 FCF",
                "answer": "−33,000",
                "grading": {
                  "kind": "number",
                  "expected": -33000.0,
                  "unit": "백만원",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "제 5 기 FCF",
                "answer": "+2,000",
                "grading": {
                  "kind": "number",
                  "expected": 2000.0,
                  "unit": "백만원",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "4",
                "sourcePart": 4,
                "label": "제 5·6·7 기 중 영업활동현금흐름이 플러스인 기",
                "answer": "제 5 기",
                "grading": {
                  "kind": "text",
                  "expected": "제 5 기",
                  "aliases": [
                    "5기",
                    "제5기",
                    "5"
                  ]
                }
              },
              {
                "id": "5",
                "sourcePart": 5,
                "label": "제 6·7 기에 모자란 현금은 영업·투자·재무활동 중 어느 활동의 현금흐름으로 메워졌는가",
                "answer": "재무활동",
                "grading": {
                  "kind": "text",
                  "expected": "재무활동",
                  "aliases": [
                    "재무활동 현금흐름",
                    "재무 활동"
                  ]
                }
              }
            ],
            "stem": "위 현금흐름표를 보고 빈칸을 채우시오. (단위: 백만원)"
          }
        ]
      }
    ]
  },
  "5": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c05-A01",
            "order": 1,
            "points": 10,
            "text": "PER을 구하는 식으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "5-1"
            ],
            "explanation": "= 시가총액 ÷ 순이익. ①은 PBR, ③은 ROE, ④는 배당수익률이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "시가총액 ÷ 자본"
              },
              {
                "id": "2",
                "text": "주가 ÷ 주당순이익(EPS)"
              },
              {
                "id": "3",
                "text": "순이익 ÷ 자본"
              },
              {
                "id": "4",
                "text": "주당 배당금 ÷ 주가"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c05-A02",
            "order": 2,
            "points": 10,
            "text": "적자 기업의 PER에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "5-1"
            ],
            "explanation": "순이익이 음수이면 PER도 음수가 될 수 있어 일반적인 가격 대비 이익 비교에 적합하지 않다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "0으로 표시되어 가장 싸 보인다"
              },
              {
                "id": "2",
                "text": "다른 기업과 그대로 비교할 수 있다"
              },
              {
                "id": "3",
                "text": "가장 높은 PER로 표시된다"
              },
              {
                "id": "4",
                "text": "계산하면 음수가 나와 의미가 없고, 앱에서는 보통 'N/A'나 '-'로 표시한다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c05-A03",
            "order": 3,
            "points": 10,
            "text": "PBR이 1보다 낮다는 것의 뜻은?",
            "type": "choice",
            "lessons": [
              "5-2"
            ],
            "explanation": "PBR = 시가총액 ÷ 자본.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "장부상 순자산보다 싸게 거래된다"
              },
              {
                "id": "2",
                "text": "회사가 적자다"
              },
              {
                "id": "3",
                "text": "부채가 자본보다 많다"
              },
              {
                "id": "4",
                "text": "이익에 비해 비싸게 평가받는다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c05-A04",
            "order": 4,
            "points": 10,
            "text": "PBR을 주로 쓰는 업종의 조합으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "5-2"
            ],
            "explanation": "장부에 나타나는 순자산이 기업 가치 판단에 중요한 제조업이나 금융업에서 PBR이 상대적으로 유용하다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "소프트웨어, 플랫폼"
              },
              {
                "id": "2",
                "text": "게임, 엔터테인먼트"
              },
              {
                "id": "3",
                "text": "공장·설비가 많은 제조업, 대출·채권 같은 금융자산이 많은 금융업"
              },
              {
                "id": "4",
                "text": "브랜드가 중요한 화장품, 패션"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c05-A05",
            "order": 5,
            "points": 10,
            "text": "PBR이 상대적으로 덜 유용한 경우는?",
            "type": "choice",
            "lessons": [
              "5-2"
            ],
            "explanation": "브랜드·기술 등의 가치가 장부에 충분히 반영되지 않으면 PBR만으로 기업 가치를 비교하기 어렵다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "공장·설비가 많을 때"
              },
              {
                "id": "2",
                "text": "브랜드·기술 같은 무형자산이 중요해 장부에 가치가 다 드러나지 않을 때"
              },
              {
                "id": "3",
                "text": "금융자산이 많을 때"
              },
              {
                "id": "4",
                "text": "이익이 들쭉날쭉할 때"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c05-A06",
            "order": 6,
            "points": 10,
            "text": "ROE가 보여주는 것은?",
            "type": "choice",
            "lessons": [
              "5-3"
            ],
            "explanation": "ROE = 순이익 ÷ 자본.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "주주의 돈으로 1년에 얼마를 벌었는지"
              },
              {
                "id": "2",
                "text": "1년 안에 갚을 빚을 감당할 수 있는지"
              },
              {
                "id": "3",
                "text": "번 돈 중 얼마를 배당했는지"
              },
              {
                "id": "4",
                "text": "주가가 순자산의 몇 배인지"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c05-A07",
            "order": 7,
            "points": 10,
            "text": "PER이 8이고 ROE가 15%인 회사의 PBR은?",
            "type": "short",
            "lessons": [
              "5-3"
            ],
            "explanation": "PBR = PER × ROE = 8 × 0.15",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 1.2,
              "unit": "배",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "1.2배"
          },
          {
            "id": "c05-A08",
            "order": 8,
            "points": 10,
            "text": "주가 50,000원, 주당 배당금 1,500원인 종목의 배당수익률은?",
            "type": "short",
            "lessons": [
              "5-4"
            ],
            "explanation": "1,500 ÷ 50,000",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 3.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "3%"
          },
          {
            "id": "c05-A09",
            "order": 9,
            "points": 10,
            "text": "주당 배당금 500원, 주당순이익(EPS) 2,000원인 회사의 배당성향은?",
            "type": "short",
            "lessons": [
              "5-4"
            ],
            "explanation": "500 ÷ 2,000",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 25.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "25%"
          },
          {
            "id": "c05-A10",
            "order": 10,
            "points": 10,
            "text": "어떤 회사의 가치를 주당 2만 원으로 추정했는데 주가가 1만 6천 원이다. 안전마진은?",
            "type": "short",
            "lessons": [
              "5-5"
            ],
            "explanation": "(2만 − 1만 6천) ÷ 2만",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 20.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "20%"
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c05-B01",
            "order": 1,
            "points": 10,
            "text": "한 종목의 배당수익률이 최근 크게 올랐다. 먼저 확인해 볼 원인으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "5-4"
            ],
            "explanation": "배당수익률 = 주당 배당금 ÷ 주가라서 주가가 떨어져도 올라간다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "반드시 회사가 배당을 늘렸다"
              },
              {
                "id": "2",
                "text": "배당성향이 낮아졌다"
              },
              {
                "id": "3",
                "text": "ROE가 낮아졌다"
              },
              {
                "id": "4",
                "text": "배당을 늘리지 않았는데 주가가 떨어져서일 수 있다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c05-B02",
            "order": 2,
            "points": 10,
            "text": "배당성향이 보여주는 것은?",
            "type": "choice",
            "lessons": [
              "5-4"
            ],
            "explanation": "배당성향 = 배당금 총액 ÷ 순이익.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "주가 대비 배당의 비율"
              },
              {
                "id": "2",
                "text": "자본 대비 이익의 비율"
              },
              {
                "id": "3",
                "text": "번 돈 중 얼마를 주주에게 나눠 주는지"
              },
              {
                "id": "4",
                "text": "매출 대비 배당의 비율"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c05-B03",
            "order": 3,
            "points": 10,
            "text": "내재가치에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "5-5"
            ],
            "explanation": "미래 현금흐름과 성장률 등 추정의 가정이 사람마다 다르므로 내재가치도 다를 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "오늘의 주가와 같다"
              },
              {
                "id": "2",
                "text": "회사가 앞으로 벌어들일 돈을 기준으로 추정한 가치로, 계산하는 사람마다 다르다"
              },
              {
                "id": "3",
                "text": "재무상태표의 자본과 같다"
              },
              {
                "id": "4",
                "text": "누구나 같은 값으로 계산된다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c05-B04",
            "order": 4,
            "points": 10,
            "text": "\"가치 함정\"에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "5-6"
            ],
            "explanation": "낮은 PER만으로 저평가라고 단정할 수 없다. 이익이 계속 줄어드는 이유와 지속 가능성을 확인해야 한다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "지표가 낮은 이유가 사업이 실제로 나빠지고 있어서일 수 있다"
              },
              {
                "id": "2",
                "text": "이익이 줄어드는 중이면 지금의 낮은 PER은 곧 높아진다"
              },
              {
                "id": "3",
                "text": "지표는 \"싸다/비싸다\"의 출발점이지 결론이 아니다"
              },
              {
                "id": "4",
                "text": "PER이 충분히 낮다면 이익이 줄고 있어도 싸다고 결론 내릴 수 있다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c05-B05",
            "order": 5,
            "points": 10,
            "text": "같은 종목의 PER이 앱마다 다르게 나온다. 가장 먼저 확인할 것은?",
            "type": "choice",
            "lessons": [
              "5-7"
            ],
            "explanation": "배당수익률도 지난해 배당 기준과 올해 예상 배당 기준이 다르다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "어느 앱이 더 최신인지"
              },
              {
                "id": "2",
                "text": "시가총액이 맞는지"
              },
              {
                "id": "3",
                "text": "계산 기준(직전 연간 이익, 최근 4개 분기 합산, 추정 이익)이 무엇인지"
              },
              {
                "id": "4",
                "text": "주가가 바뀌었는지"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c05-B06",
            "order": 6,
            "points": 10,
            "text": "위 자료에서 시그마부품이 지표상 싸 보여도 그렇게 결론 내리기 위험한 이유는?",
            "type": "choice",
            "lessons": [
              "5-6"
            ],
            "explanation": "이익이 줄면 지금의 낮은 PER은 곧 높아진다(20번 (3)). 사업이 나빠져서 싸 보이는 가치 함정일 수 있다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q5_지표비교.png",
            "choices": [
              {
                "id": "1",
                "text": "PBR이 1보다 낮아서"
              },
              {
                "id": "2",
                "text": "순이익이 2년 사이 절반으로 줄고 있어서"
              },
              {
                "id": "3",
                "text": "배당을 주지 않아서"
              },
              {
                "id": "4",
                "text": "발행 주식 수가 많아서"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c05-B07",
            "order": 7,
            "points": 10,
            "text": "가상 회사 G사의 시가총액 6,000억, 순이익 400억이다. PER은?",
            "type": "short",
            "lessons": [
              "5-1"
            ],
            "explanation": "6,000 ÷ 400",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 15.0,
              "unit": "배",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "15배"
          },
          {
            "id": "c05-B08",
            "order": 8,
            "points": 10,
            "text": "경기를 많이 타는 업종에서 PER이 가장 낮아 보이기 쉬운 때는 호황 때와 불황 때 중 어느 쪽인가?",
            "type": "short",
            "lessons": [
              "5-6"
            ],
            "explanation": "호황 때 이익이 커서 PER이 가장 낮아 보인다.",
            "explanationOrigin": "source",
            "grading": {
              "kind": "text",
              "expected": "호황 때",
              "aliases": [
                "호황",
                "호황기"
              ]
            },
            "answer": "호황 때"
          },
          {
            "id": "c05-B09",
            "order": 9,
            "points": 10,
            "text": "위 자료로 빈칸을 채우시오.\n(1) 오메가부품의 PER (2) 시그마부품의 PER\n(3) 오메가부품의 PBR (4) 시그마부품의 PBR",
            "type": "multi",
            "lessons": [
              "5-1",
              "5-2"
            ],
            "explanation": "3,000 ÷ 200, 1,200 ÷ 200, 3,000 ÷ 1,500, 1,200 ÷ 2,000",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q5_지표비교.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "오메가부품의 PER",
                "answer": "15배",
                "grading": {
                  "kind": "number",
                  "expected": 15.0,
                  "unit": "배",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "시그마부품의 PER",
                "answer": "6배",
                "grading": {
                  "kind": "number",
                  "expected": 6.0,
                  "unit": "배",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "오메가부품의 PBR",
                "answer": "2.0배",
                "grading": {
                  "kind": "number",
                  "expected": 2.0,
                  "unit": "배",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "4",
                "sourcePart": 4,
                "label": "시그마부품의 PBR",
                "answer": "0.6배",
                "grading": {
                  "kind": "number",
                  "expected": 0.6,
                  "unit": "배",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 자료로 빈칸을 채우시오."
          },
          {
            "id": "c05-B10",
            "order": 10,
            "points": 10,
            "text": "위 자료로 빈칸을 채우시오.\n(1) 오메가부품의 ROE(소수점 첫째 자리)\n(2) 시그마부품의 배당수익률\n(3) 시그마부품의 순이익이 내년에 100억으로 줄고 시가총액이 그대로라면 PER",
            "type": "multi",
            "lessons": [
              "5-3",
              "5-4",
              "5-6"
            ],
            "explanation": "200 ÷ 1,500, 600 ÷ 12,000, 1,200 ÷ 100",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q5_지표비교.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "오메가부품의 ROE(소수점 첫째 자리)",
                "answer": "13.3%",
                "grading": {
                  "kind": "number",
                  "expected": 13.3,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": 1
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "시그마부품의 배당수익률",
                "answer": "5.0%",
                "grading": {
                  "kind": "number",
                  "expected": 5.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "시그마부품의 순이익이 내년에 100억으로 줄고 시가총액이 그대로라면 PER",
                "answer": "12배",
                "grading": {
                  "kind": "number",
                  "expected": 12.0,
                  "unit": "배",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 자료로 빈칸을 채우시오."
          }
        ]
      }
    ]
  },
  "6": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c06-A01",
            "order": 1,
            "points": 10,
            "text": "YoY 성장률에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "6-1"
            ],
            "explanation": "②는 CAGR이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "작년 같은 기간과 비교한 증가율"
              },
              {
                "id": "2",
                "text": "여러 해 동안 매년 평균 몇 %씩 성장했는지"
              },
              {
                "id": "3",
                "text": "이번 분기와 직전 분기의 차이"
              },
              {
                "id": "4",
                "text": "시장 점유율의 변화"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c06-A02",
            "order": 2,
            "points": 10,
            "text": "CAGR을 쓰는 이유로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "6-1"
            ],
            "explanation": "CAGR은 시작값과 끝값을 이용해 기간 전체의 성장률을 일정한 연간 복리 성장률로 환산한다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "가장 많이 성장한 해만 보려고"
              },
              {
                "id": "2",
                "text": "성장률이 가장 낮았던 해를 찾으려고"
              },
              {
                "id": "3",
                "text": "해마다 성장률이 들쭉날쭉해도 \"매년 같은 비율로 자랐다면 몇 %인가\"로 바꿔 비교하려고"
              },
              {
                "id": "4",
                "text": "이익을 매출로 바꾸려고"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c06-A03",
            "order": 3,
            "points": 10,
            "text": "매출은 매년 늘지만 영업이익은 늘지 않는다. 먼저 확인할 것으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "6-1"
            ],
            "explanation": "매출 성장과 이익 성장을 함께 본다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "시가총액"
              },
              {
                "id": "2",
                "text": "배당성향"
              },
              {
                "id": "3",
                "text": "발행 주식 수"
              },
              {
                "id": "4",
                "text": "비용 구조"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c06-A04",
            "order": 4,
            "points": 10,
            "text": "시장 규모를 볼 때 구분해서 봐야 하는 두 경우는?",
            "type": "choice",
            "lessons": [
              "6-2"
            ],
            "explanation": "시장 규모는 성장의 한계를 정한다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "시장 자체가 커지는 중인지, 정체된 시장에서 점유율을 뺏는 중인지"
              },
              {
                "id": "2",
                "text": "국내 시장인지, 해외 시장인지"
              },
              {
                "id": "3",
                "text": "코스피 상장인지, 코스닥 상장인지"
              },
              {
                "id": "4",
                "text": "대기업 시장인지, 소비자 시장인지"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c06-A05",
            "order": 5,
            "points": 10,
            "text": "다음 중 경쟁 우위의 예가 아닌 것은?",
            "type": "choice",
            "lessons": [
              "6-3"
            ],
            "explanation": "주가 상승은 결과이지, 남이 따라 하지 못하는 이유가 아니다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "바꾸기 어려운 구조(전환 비용)"
              },
              {
                "id": "2",
                "text": "규모의 경제"
              },
              {
                "id": "3",
                "text": "최근 1년간 높은 주가 상승률"
              },
              {
                "id": "4",
                "text": "기술·특허"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c06-A06",
            "order": 6,
            "points": 10,
            "text": "경쟁 우위가 숫자로 드러나는 흔적으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "6-3"
            ],
            "explanation": "핵심은 \"오래\"다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "PER이 업종 평균보다 높다"
              },
              {
                "id": "2",
                "text": "이익률이 업종 평균보다 오래 높게 유지된다"
              },
              {
                "id": "3",
                "text": "발행 주식 수가 많다"
              },
              {
                "id": "4",
                "text": "매출이 한 해 크게 늘었다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c06-A07",
            "order": 7,
            "points": 10,
            "text": "매출이 100억에서 2년 뒤 121억이 됐다. CAGR은?",
            "type": "short",
            "lessons": [
              "6-1"
            ],
            "explanation": "100 → 110 → 121",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 10.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "10%"
          },
          {
            "id": "c06-A08",
            "order": 8,
            "points": 10,
            "text": "매출이 100억에서 2년 뒤 144억이 됐다. CAGR은?",
            "type": "short",
            "lessons": [
              "6-1"
            ],
            "explanation": "100 → 120 → 144",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 20.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "20%"
          },
          {
            "id": "c06-A09",
            "order": 9,
            "points": 10,
            "text": "20X2년 매출과 20X6년 매출로 CAGR을 구할 때 경과 햇수는?",
            "type": "short",
            "lessons": [
              "6-1"
            ],
            "explanation": "경과 햇수 = 마지막 연도 − 처음 연도",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 4.0,
              "unit": "년",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "4년"
          },
          {
            "id": "c06-A10",
            "order": 10,
            "points": 10,
            "text": "사용자가 많을수록 서비스의 가치가 커지는 구조를 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "6-3"
            ],
            "explanation": "이용자가 늘수록 다른 이용자에게도 서비스 가치가 커지는 현상을 네트워크 효과라고 한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "네트워크 효과",
              "aliases": [
                "network effect"
              ]
            },
            "answer": "네트워크 효과"
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c06-B01",
            "order": 1,
            "points": 10,
            "text": "적자 기업을 볼 때 쓰기 어려운 기준은?",
            "type": "choice",
            "lessons": [
              "6-4"
            ],
            "explanation": "적자면 PER로 평가할 수 없다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "PSR"
              },
              {
                "id": "2",
                "text": "매출총이익률"
              },
              {
                "id": "3",
                "text": "현금 소진 속도"
              },
              {
                "id": "4",
                "text": "PER"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c06-B02",
            "order": 2,
            "points": 10,
            "text": "적자 기업이 유상증자로 돈을 조달하면 기존 주주에게 생기는 일은?",
            "type": "choice",
            "lessons": [
              "6-4"
            ],
            "explanation": "신주가 발행되면 기존 주주가 비례해 참여하지 않는 경우 보유 지분율이 낮아질 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "지분이 희석된다"
              },
              {
                "id": "2",
                "text": "배당이 늘어난다"
              },
              {
                "id": "3",
                "text": "PER이 계산 가능해진다"
              },
              {
                "id": "4",
                "text": "아무 영향이 없다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c06-B03",
            "order": 3,
            "points": 10,
            "text": "PER·PSR이 높다는 것의 뜻으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "6-5",
              "2-4"
            ],
            "explanation": "1주 가격이 높다는 뜻이 아니다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "1주 가격이 비싸다"
              },
              {
                "id": "2",
                "text": "회사가 적자다"
              },
              {
                "id": "3",
                "text": "앞으로의 높은 성장이 이미 가격에 반영돼 있다"
              },
              {
                "id": "4",
                "text": "배당을 많이 준다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c06-B04",
            "order": 4,
            "points": 10,
            "text": "금리가 오를 때 성장주 가격이 더 크게 흔들리는 이유로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "6-5"
            ],
            "explanation": "할인율이 높아지면 미래에 받을 돈의 현재 가치가 작아지고, 먼 미래 이익 비중이 클수록 영향이 커질 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "성장주는 배당을 많이 주기 때문이다"
              },
              {
                "id": "2",
                "text": "먼 미래의 이익을 현재 가치로 낮게 평가하게 되기 때문이다"
              },
              {
                "id": "3",
                "text": "성장주는 1주 가격이 비싸기 때문이다"
              },
              {
                "id": "4",
                "text": "성장주는 대부분 코스피 종목이기 때문이다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c06-B05",
            "order": 5,
            "points": 10,
            "text": "현재 가치에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "6-5"
            ],
            "explanation": "금리 연 5%면 10년 뒤 100만 원의 지금 가치는 약 61만 원이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "오늘 받는 100만 원과 10년 뒤 받는 100만 원의 가치는 같다"
              },
              {
                "id": "2",
                "text": "금리가 높을수록 미래 돈의 지금 가치는 커진다"
              },
              {
                "id": "3",
                "text": "돈을 받는 날이 멀수록 지금 가치는 커진다"
              },
              {
                "id": "4",
                "text": "금리가 높을수록, 돈을 받는 날이 멀수록 지금 가치는 작아진다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c06-B06",
            "order": 6,
            "points": 10,
            "text": "위 자료의 람다커머스처럼 매출은 빠르게 늘지만 이익률이 떨어질 때 먼저 확인할 것은?",
            "type": "choice",
            "lessons": [
              "6-1"
            ],
            "explanation": "매출만 늘고 이익이 늘지 않으면 비용 구조를 확인한다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q6_성장비교.png",
            "choices": [
              {
                "id": "1",
                "text": "시가총액"
              },
              {
                "id": "2",
                "text": "비용 구조"
              },
              {
                "id": "3",
                "text": "발행 주식 수"
              },
              {
                "id": "4",
                "text": "배당성향"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c06-B07",
            "order": 7,
            "points": 10,
            "text": "가상 회사 I사의 시가총액 2,000억, 매출액 500억이다. PSR은?",
            "type": "short",
            "lessons": [
              "6-4"
            ],
            "explanation": "2,000 ÷ 500",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 4.0,
              "unit": "배",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "4배"
          },
          {
            "id": "c06-B08",
            "order": 8,
            "points": 10,
            "text": "적자 기업 J사는 현금 600억을 가지고 있고, 1년에 현금을 200억씩 쓰고 있다. 지금 현금으로 몇 년을 버틸 수 있는가?",
            "type": "short",
            "lessons": [
              "6-4"
            ],
            "explanation": "600 ÷ 200",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 3.0,
              "unit": "년",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "3년"
          },
          {
            "id": "c06-B09",
            "order": 9,
            "points": 10,
            "text": "위 자료로 빈칸을 채우시오.\n(1) 20X4 → 20X6의 경과 햇수\n(2) 카파플랫폼의 매출 CAGR\n(3) 람다커머스의 매출 CAGR",
            "type": "multi",
            "lessons": [
              "6-1"
            ],
            "explanation": "500 → 600 → 720(매년 1.2배), 500 → 650 → 845(매년 1.3배)",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q6_성장비교.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "20X4 → 20X6의 경과 햇수",
                "answer": "2년",
                "grading": {
                  "kind": "number",
                  "expected": 2.0,
                  "unit": "년",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "카파플랫폼의 매출 CAGR",
                "answer": "20%",
                "grading": {
                  "kind": "number",
                  "expected": 20.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "람다커머스의 매출 CAGR",
                "answer": "30%",
                "grading": {
                  "kind": "number",
                  "expected": 30.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 자료로 빈칸을 채우시오."
          },
          {
            "id": "c06-B10",
            "order": 10,
            "points": 10,
            "text": "위 자료로 빈칸을 채우시오.\n(1) 높은 이익률을 꾸준히 유지해 경쟁 우위의 흔적이 보이는 회사\n(2) 20X6년 람다커머스의 시가총액이 1,690억이라면 PSR",
            "type": "multi",
            "lessons": [
              "6-3",
              "6-4"
            ],
            "explanation": "영업이익률 18 → 19 → 20%, PSR = 1,690 ÷ 845",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q6_성장비교.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "높은 이익률을 꾸준히 유지해 경쟁 우위의 흔적이 보이는 회사",
                "answer": "카파플랫폼",
                "grading": {
                  "kind": "text",
                  "expected": "카파플랫폼",
                  "aliases": []
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "20X6년 람다커머스의 시가총액이 1,690억이라면 PSR",
                "answer": "2배",
                "grading": {
                  "kind": "number",
                  "expected": 2.0,
                  "unit": "배",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 자료로 빈칸을 채우시오."
          }
        ]
      }
    ]
  },
  "7": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c07-A01",
            "order": 1,
            "points": 10,
            "text": "일봉 대신 월봉으로 볼 때 더 잘 보이는 것은?",
            "type": "choice",
            "lessons": [
              "7-1"
            ],
            "explanation": "봉의 단위가 클수록 큰 흐름이 보인다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "하루 안의 가격 변동"
              },
              {
                "id": "2",
                "text": "큰 흐름"
              },
              {
                "id": "3",
                "text": "거래가 체결된 시각"
              },
              {
                "id": "4",
                "text": "호가"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c07-A02",
            "order": 2,
            "points": 10,
            "text": "선 차트로는 알 수 없는 것은?",
            "type": "choice",
            "lessons": [
              "7-2"
            ],
            "explanation": "선 차트는 종가만 이은 차트다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "장기적인 가격 흐름"
              },
              {
                "id": "2",
                "text": "매일의 종가"
              },
              {
                "id": "3",
                "text": "하루 안에서 가격이 얼마나 출렁였는지"
              },
              {
                "id": "4",
                "text": "기간 수익률"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c07-A03",
            "order": 3,
            "points": 10,
            "text": "어느 날 시가 10,000원, 고가 10,800원, 저가 9,500원, 종가 9,700원이었다. 이날 캔들(국내 차트 기준)에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "7-3"
            ],
            "explanation": "종가가 시가보다 낮아 음봉이다. 몸통은 시가–종가, 꼬리는 고가·저가.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "양봉(빨강)이다"
              },
              {
                "id": "2",
                "text": "몸통은 9,500–10,800원 구간이다"
              },
              {
                "id": "3",
                "text": "꼬리는 시가와 종가를 나타낸다"
              },
              {
                "id": "4",
                "text": "음봉(파랑)이고, 몸통은 9,700–10,000원 구간이다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c07-A04",
            "order": 4,
            "points": 10,
            "text": "캔들의 시가와 종가에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "7-3"
            ],
            "explanation": "시가는 기간의 첫 거래 가격이고 종가는 마지막 거래 가격이다. 고가와 저가는 기간 중 최고·최저 가격이다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "시가는 그 기간의 최고가다"
              },
              {
                "id": "2",
                "text": "종가는 그 기간의 최저가다"
              },
              {
                "id": "3",
                "text": "시가는 그 기간의 첫 가격, 종가는 그 기간의 마지막 가격이다"
              },
              {
                "id": "4",
                "text": "시가와 종가는 항상 같다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c07-A05",
            "order": 5,
            "points": 10,
            "text": "수익률 비교 차트에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "7-7"
            ],
            "explanation": "보통 배당은 빼고 가격 변화만 비교해, 배당이 많은 종목은 실제로 번 돈보다 낮게 보인다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "시작점을 0%(또는 100)로 맞춰 함께 그린다"
              },
              {
                "id": "2",
                "text": "가격 단위가 다른 종목끼리 같은 기간에 누가 더 올랐는지 비교할 수 있다"
              },
              {
                "id": "3",
                "text": "배당까지 포함해 실제로 번 돈을 보여준다"
              },
              {
                "id": "4",
                "text": "한 종목과 코스피 지수를 같은 기간으로 비교할 수 있다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c07-A06",
            "order": 6,
            "points": 10,
            "text": "위 5일 일봉을 선 차트로 그리면 D3에서 보이지 않게 되는 것은?",
            "type": "choice",
            "lessons": [
              "7-2"
            ],
            "explanation": "선 차트는 종가만 잇기 때문에 D3은 약 9,700원 → 9,800원으로 조금 오른 날로만 보인다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q7a_캔들5일.png",
            "choices": [
              {
                "id": "1",
                "text": "종가"
              },
              {
                "id": "2",
                "text": "고가와 저가(긴 꼬리)"
              },
              {
                "id": "3",
                "text": "날짜"
              },
              {
                "id": "4",
                "text": "전날 종가 대비 변화"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c07-A07",
            "order": 7,
            "points": 10,
            "text": "바 차트(OHLC)에서 막대 왼쪽의 짧은 가지가 나타내는 가격은?",
            "type": "short",
            "lessons": [
              "7-4"
            ],
            "explanation": "오른쪽 가지가 종가다.",
            "explanationOrigin": "source",
            "grading": {
              "kind": "text",
              "expected": "시가",
              "aliases": [
                "시초가"
              ]
            },
            "answer": "시가"
          },
          {
            "id": "c07-A08",
            "order": 8,
            "points": 10,
            "text": "일정 기간 상승폭과 하락폭의 비율을 0–100으로 나타낸 보조지표의 이름은?",
            "type": "short",
            "lessons": [
              "7-9"
            ],
            "explanation": "RSI는 일정 기간 상승폭과 하락폭의 상대적 크기를 0~100으로 표시하는 보조지표다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "RSI",
              "aliases": [
                "상대강도지수"
              ]
            },
            "answer": "RSI"
          },
          {
            "id": "c07-A09",
            "order": 9,
            "points": 10,
            "text": "1분·5분처럼 짧은 시간 단위로 그린 봉을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "7-1"
            ],
            "explanation": "분봉은 1분이나 5분처럼 분 단위로 가격을 묶은 봉이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "분봉",
              "aliases": [
                "분 단위 봉"
              ]
            },
            "answer": "분봉"
          },
          {
            "id": "c07-A10",
            "order": 10,
            "points": 10,
            "text": "위 5일 일봉을 보고 빈칸을 채우시오.\n(1) 음봉인 날(모두) (2) 하루 동안 가격이 가장 크게 오간 날\n(3) 양봉인 날의 수",
            "type": "multi",
            "lessons": [
              "7-3"
            ],
            "explanation": "D3은 꼬리가 가장 길어 하루 안에서 가격이 크게 오갔다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q7a_캔들5일.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "음봉인 날(모두)",
                "answer": "D2, D5",
                "grading": {
                  "kind": "unorderedSet",
                  "expected": [
                    "D2",
                    "D5"
                  ],
                  "aliasesPerItem": {},
                  "separators": [
                    ",",
                    "공백",
                    "/",
                    "·",
                    "및",
                    "와",
                    "과"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "하루 동안 가격이 가장 크게 오간 날",
                "answer": "D3",
                "grading": {
                  "kind": "text",
                  "expected": "D3",
                  "aliases": []
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "양봉인 날의 수",
                "answer": "3일(D1, D3, D4)",
                "grading": {
                  "kind": "number",
                  "expected": 3.0,
                  "unit": "일",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 5일 일봉을 보고 빈칸을 채우시오."
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c07-B01",
            "order": 1,
            "points": 10,
            "text": "미국·유럽 자료의 캔들 차트를 볼 때 알아야 할 점으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "7-3"
            ],
            "explanation": "같은 앱에서도 설정으로 색을 바꿀 수 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "대개 초록이 상승, 빨강이 하락이라 범례나 설정부터 확인한다"
              },
              {
                "id": "2",
                "text": "색의 뜻은 전 세계 어디서나 같다"
              },
              {
                "id": "3",
                "text": "빨강은 항상 상승이다"
              },
              {
                "id": "4",
                "text": "해외 차트에는 꼬리가 없다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c07-B02",
            "order": 2,
            "points": 10,
            "text": "거래량에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "7-5"
            ],
            "explanation": "거래량은 거래된 주식 수이지 사람 수가 아니다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "거래된 주식 수다"
              },
              {
                "id": "2",
                "text": "거래한 사람의 수다"
              },
              {
                "id": "3",
                "text": "큰손 한 명이 많이 사고팔아도 거래량은 커진다"
              },
              {
                "id": "4",
                "text": "거래량만으로는 앞으로 오를지 내릴지 알 수 없다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c07-B03",
            "order": 3,
            "points": 10,
            "text": "로그 차트를 쓰는 것이 알맞은 경우는?",
            "type": "choice",
            "lessons": [
              "7-6"
            ],
            "explanation": "로그 차트는 세로축 간격이 비율 기준이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "하루 안의 출렁임을 볼 때"
              },
              {
                "id": "2",
                "text": "거래량을 비교할 때"
              },
              {
                "id": "3",
                "text": "1주일치 일봉을 볼 때"
              },
              {
                "id": "4",
                "text": "긴 기간 동안 가격이 몇 배로 오른 종목의 초반 움직임을 볼 때"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c07-B04",
            "order": 4,
            "points": 10,
            "text": "볼린저 밴드에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "7-9"
            ],
            "explanation": "출렁이는 폭은 표준편차로 계산한다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "거래량을 띠로 그린 것이다"
              },
              {
                "id": "2",
                "text": "이동평균선 위아래로 \"평소 출렁이는 폭\"만큼 띄운 띠다"
              },
              {
                "id": "3",
                "text": "0–100 사이의 숫자로 나타낸 지표다"
              },
              {
                "id": "4",
                "text": "앞으로의 가격 범위를 알려준다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c07-B05",
            "order": 5,
            "points": 10,
            "text": "보조지표에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "7-9"
            ],
            "explanation": "이 문항의 RSI·MACD 등 가격 기반 보조지표는 과거 가격을 계산해 표현한 것으로 미래를 보장하지 않는다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "과거 가격에 없던 새로운 정보를 더해 준다"
              },
              {
                "id": "2",
                "text": "RSI는 일정 기간 상승폭과 하락폭의 비율을 0–100으로 나타낸 값이다"
              },
              {
                "id": "3",
                "text": "MACD는 단기·장기 이동평균의 차이로 흐름의 변화를 보는 값이다"
              },
              {
                "id": "4",
                "text": "모두 과거 가격을 다시 계산한 것이다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c07-B06",
            "order": 6,
            "points": 10,
            "text": "PER 밴드 차트로 알 수 있는 것은?",
            "type": "choice",
            "lessons": [
              "7-10"
            ],
            "explanation": "PER 밴드는 현재 평가 수준을 그 기업의 과거 평가 범위와 비교하는 데 이용한다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "앞으로의 주가"
              },
              {
                "id": "2",
                "text": "다른 업종과의 PER 차이"
              },
              {
                "id": "3",
                "text": "하루 거래량"
              },
              {
                "id": "4",
                "text": "지금의 PER이 그 회사의 과거 범위에서 높은 편인지 낮은 편인지"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c07-B07",
            "order": 7,
            "points": 10,
            "text": "캔들 하나에 담기는 네 가지 가격은?",
            "type": "short",
            "lessons": [
              "7-3"
            ],
            "explanation": "캔들은 해당 기간의 시가·고가·저가·종가 네 가지를 나타낸다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "unorderedSet",
              "expected": [
                "시가",
                "고가",
                "저가",
                "종가"
              ],
              "aliasesPerItem": {},
              "separators": [
                ",",
                "공백",
                "/",
                "·",
                "및",
                "와",
                "과"
              ]
            },
            "answer": "시가, 고가, 저가, 종가"
          },
          {
            "id": "c07-B08",
            "order": 8,
            "points": 10,
            "text": "이동평균선이 가격보다 늦게 움직이는 성질을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "7-8"
            ],
            "explanation": "이동평균은 과거 가격을 평균하므로 가격의 변화를 뒤늦게 반영하는 후행성이 있다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "후행성",
              "aliases": [
                "후행"
              ]
            },
            "answer": "후행성"
          },
          {
            "id": "c07-B09",
            "order": 9,
            "points": 10,
            "text": "거래량이 아주 적은 종목에서 원하는 가격에 사고팔기 어려운 문제와 관련된 개념은?",
            "type": "short",
            "lessons": [
              "7-5"
            ],
            "explanation": "유동성이 낮으면 상대 주문이 부족해 원하는 가격에 거래하기 어려울 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "유동성",
              "aliases": [
                "liquidity"
              ]
            },
            "answer": "유동성"
          },
          {
            "id": "c07-B10",
            "order": 10,
            "points": 10,
            "text": "위 두 종목 차트를 보고 빈칸을 채우시오.\n(1) 오메가부품의 1년 수익률 (2) 에타소프트의 1년 수익률\n(3) 두 종목의 시작점을 0%(또는 100)로 맞춰, 1년 동안 누가 더 올랐는지 비교하는 차트의 이름",
            "type": "multi",
            "lessons": [
              "7-6",
              "7-7"
            ],
            "explanation": "같은 금액 축에서는 싼 종목이 평평하게 보여 착각하기 쉽다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q7b_두종목가격.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "오메가부품의 1년 수익률",
                "answer": "+30%",
                "grading": {
                  "kind": "number",
                  "expected": 30.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "에타소프트의 1년 수익률",
                "answer": "+80%",
                "grading": {
                  "kind": "number",
                  "expected": 80.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "두 종목의 시작점을 0%(또는 100)로 맞춰, 1년 동안 누가 더 올랐는지 비교하는 차트의 이름",
                "answer": "수익률 비교 차트",
                "grading": {
                  "kind": "text",
                  "expected": "수익률 비교 차트",
                  "aliases": [
                    "수익률 비교 그래프"
                  ]
                }
              }
            ],
            "stem": "위 두 종목 차트를 보고 빈칸을 채우시오."
          }
        ]
      }
    ]
  },
  "8": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c08-A01",
            "order": 1,
            "points": 10,
            "text": "상승 추세를 바르게 설명한 것은?",
            "type": "choice",
            "lessons": [
              "8-1"
            ],
            "explanation": "④는 횡보다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "종가가 전날보다 높은 날이 많은 흐름"
              },
              {
                "id": "2",
                "text": "고점과 저점이 함께 높아지는 흐름"
              },
              {
                "id": "3",
                "text": "거래량이 늘어나는 흐름"
              },
              {
                "id": "4",
                "text": "일정 범위 안에서 오르내리는 흐름"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c08-A02",
            "order": 2,
            "points": 10,
            "text": "횡보를 바르게 설명한 것은?",
            "type": "choice",
            "lessons": [
              "8-1"
            ],
            "explanation": "횡보는 가격이 일정한 범위 안에서 오르내리는 흐름이다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "고점과 저점이 함께 높아지는 흐름"
              },
              {
                "id": "2",
                "text": "고점과 저점이 함께 낮아지는 흐름"
              },
              {
                "id": "3",
                "text": "가격이 한 번에 크게 오르는 흐름"
              },
              {
                "id": "4",
                "text": "일정 범위 안에서 오르내리는 흐름"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c08-A03",
            "order": 3,
            "points": 10,
            "text": "같은 종목의 차트를 1개월로 볼 때와 3년으로 볼 때에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "8-1"
            ],
            "explanation": "짧은 기간의 하락이 긴 기간의 상승 추세 안에 포함되는 등 관찰 기간에 따라 추세가 다르게 보일 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "보는 기간에 따라 추세가 다르게 보일 수 있다"
              },
              {
                "id": "2",
                "text": "기간과 상관없이 추세는 항상 같다"
              },
              {
                "id": "3",
                "text": "짧은 기간 차트가 항상 정확하다"
              },
              {
                "id": "4",
                "text": "긴 기간 차트에는 추세가 없다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c08-A04",
            "order": 4,
            "points": 10,
            "text": "골든크로스에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "8-2"
            ],
            "explanation": "흐름이 바뀌었다는 표시로 흔히 쓰이지만, 이후 그 방향으로 간다는 보장은 없다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "가격이 장기 이동평균선 아래로 내려가는 것으로, 하락이 보장된다"
              },
              {
                "id": "2",
                "text": "장기선이 단기선을 위로 뚫는 것이다"
              },
              {
                "id": "3",
                "text": "단기선이 장기선을 위로 뚫는 것으로, 이후 가격이 오른다는 보장은 없다"
              },
              {
                "id": "4",
                "text": "가격이 최고가를 넘어서는 것이다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c08-A05",
            "order": 5,
            "points": 10,
            "text": "여러 기간의 이동평균선이 같은 방향으로 늘어서 있다는 것의 뜻은?",
            "type": "choice",
            "lessons": [
              "8-2"
            ],
            "explanation": "여러 기간의 이동평균선이 같은 방향으로 정렬되어 있으면 비교적 뚜렷한 흐름을 나타낼 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "횡보 구간이다"
              },
              {
                "id": "2",
                "text": "흐름이 뚜렷한 구간이다"
              },
              {
                "id": "3",
                "text": "거래량이 적은 구간이다"
              },
              {
                "id": "4",
                "text": "곧 방향이 바뀐다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c08-A06",
            "order": 6,
            "points": 10,
            "text": "이동평균선으로 흐름을 볼 때의 한계로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "8-2",
              "7-8"
            ],
            "explanation": "이동평균선은 후행성이 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "장기 흐름을 볼 수 없다"
              },
              {
                "id": "2",
                "text": "거래량을 반영하지 않아 쓸 수 없다"
              },
              {
                "id": "3",
                "text": "하루 단위로만 계산된다"
              },
              {
                "id": "4",
                "text": "방향 전환을 늦게 알려준다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c08-A07",
            "order": 7,
            "points": 10,
            "text": "값들이 평균에서 얼마나 퍼져 있는지를 숫자 하나로 나타낸 것을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "8-4"
            ],
            "explanation": "표준편차는 값들이 평균 주위에 얼마나 퍼져 있는지를 나타내는 지표다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "표준편차",
              "aliases": [
                "standard deviation"
              ]
            },
            "answer": "표준편차"
          },
          {
            "id": "c08-A08",
            "order": 8,
            "points": 10,
            "text": "전날 종가가 10,000원인데 오늘 11,000원으로 시작해 11,000–11,400원 사이에서 움직였다.\n(1) 오늘 안의 폭 (2) 전날 종가까지 포함한 실제 범위",
            "type": "multi",
            "lessons": [
              "8-4"
            ],
            "explanation": "전날 종가 10,000원 → 오늘 고가 11,400원",
            "explanationOrigin": "source",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "오늘 안의 폭",
                "answer": "400원",
                "grading": {
                  "kind": "number",
                  "expected": 400.0,
                  "unit": "원",
                  "scaleToWon": 1,
                  "expectedWon": 400.0,
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "전날 종가까지 포함한 실제 범위",
                "answer": "1,400원",
                "grading": {
                  "kind": "number",
                  "expected": 1400.0,
                  "unit": "원",
                  "scaleToWon": 1,
                  "expectedWon": 1400.0,
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "전날 종가가 10,000원인데 오늘 11,000원으로 시작해 11,000–11,400원 사이에서 움직였다."
          },
          {
            "id": "c08-A09",
            "order": 9,
            "points": 10,
            "text": "하루 동안 가격이 움직인 폭의 평균을, 갭까지 포함해 잰 지표의 영문 약어는?",
            "type": "short",
            "lessons": [
              "8-4"
            ],
            "explanation": "ATR은 Average True Range의 약어로 갭을 포함한 실제 범위의 평균이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "ATR",
              "aliases": [
                "평균 실제 범위",
                "Average True Range"
              ]
            },
            "answer": "ATR"
          },
          {
            "id": "c08-A10",
            "order": 10,
            "points": 10,
            "text": "단기 이동평균선이 장기 이동평균선을 아래로 뚫는 것을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "8-2"
            ],
            "explanation": "단기 이동평균선이 장기 이동평균선을 위에서 아래로 통과하는 것을 데드크로스라 한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "데드크로스",
              "aliases": [
                "dead cross",
                "death cross"
              ]
            },
            "answer": "데드크로스"
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c08-B01",
            "order": 1,
            "points": 10,
            "text": "저항에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "8-3"
            ],
            "explanation": "②는 지지다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "가격이 여러 번 올라가다 멈춘 구간"
              },
              {
                "id": "2",
                "text": "가격이 여러 번 내려가다 멈춘 구간"
              },
              {
                "id": "3",
                "text": "이동평균선과 가격이 만나는 지점"
              },
              {
                "id": "4",
                "text": "거래량이 가장 많은 날의 가격"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c08-B02",
            "order": 2,
            "points": 10,
            "text": "거짓 돌파에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "8-3"
            ],
            "explanation": "저항선을 넘어선 뒤 그 흐름이 이어지지 않고 원래 범위로 돌아오는 것이 거짓 돌파의 예다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "돌파가 일어나지 않은 것"
              },
              {
                "id": "2",
                "text": "거래량 없이 오른 것"
              },
              {
                "id": "3",
                "text": "저항을 넘어선 뒤 다시 원래 범위로 돌아오는 것"
              },
              {
                "id": "4",
                "text": "지지선 아래로 떨어진 것"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c08-B03",
            "order": 3,
            "points": 10,
            "text": "두 종목의 변동성을 표준편차로 비교할 때 쓰는 것은?",
            "type": "choice",
            "lessons": [
              "8-4"
            ],
            "explanation": "볼린저 밴드는 가격의 표준편차로 띠의 폭을 정한다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "가격의 표준편차"
              },
              {
                "id": "2",
                "text": "수익률의 표준편차"
              },
              {
                "id": "3",
                "text": "거래량의 표준편차"
              },
              {
                "id": "4",
                "text": "시가총액의 표준편차"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c08-B04",
            "order": 4,
            "points": 10,
            "text": "ATR(평균 실제 범위)에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "8-4"
            ],
            "explanation": "ATR은 원 단위로 잰다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "하루 거래량의 평균이다"
              },
              {
                "id": "2",
                "text": "하루 안의 고가와 저가 차이만 잰다"
              },
              {
                "id": "3",
                "text": "비율(%)로 재기 때문에 어느 종목이든 그대로 비교할 수 있다"
              },
              {
                "id": "4",
                "text": "전날 종가와 벌어진 차이(갭)까지 포함해 하루 동안 움직인 폭을 잰다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c08-B05",
            "order": 5,
            "points": 10,
            "text": "1만 원짜리 종목과 50만 원짜리 종목의 ATR을 비교하는 방법으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "8-4"
            ],
            "explanation": "ATR은 가격 단위이므로 주가로 나누어 비율로 환산하면 가격 수준이 다른 종목을 비교하기 쉬워진다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "ATR을 주가로 나눠 비율로 본다"
              },
              {
                "id": "2",
                "text": "원 단위 ATR을 그대로 비교한다"
              },
              {
                "id": "3",
                "text": "거래량으로 나눈다"
              },
              {
                "id": "4",
                "text": "비교할 수 없으므로 표준편차만 본다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c08-B06",
            "order": 6,
            "points": 10,
            "text": "차트 분석의 한계로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "8-5"
            ],
            "explanation": "그래서 규칙으로 정하고 검증하는 방법이 나왔다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "같은 모양이 나오면 같은 결과가 나온다"
              },
              {
                "id": "2",
                "text": "누가 봐도 해석이 같다"
              },
              {
                "id": "3",
                "text": "같은 모양이 같은 결과를 보장하지 않고, 사람마다 해석이 다르다"
              },
              {
                "id": "4",
                "text": "미래 가격의 기록이다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c08-B07",
            "order": 7,
            "points": 10,
            "text": "일정 범위 안에서 가격이 오르내리는 흐름을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "8-1"
            ],
            "explanation": "고점과 저점이 일정 범위에 머무르는 흐름을 횡보라고 한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "횡보",
              "aliases": [
                "횡보 구간",
                "횡보 추세"
              ]
            },
            "answer": "횡보"
          },
          {
            "id": "c08-B08",
            "order": 8,
            "points": 10,
            "text": "위 차트를 보고 빈칸을 채우시오.\n(1) 구간 ①의 흐름 (2) 구간 ②의 흐름",
            "type": "multi",
            "lessons": [
              "8-1"
            ],
            "explanation": "②는 고점과 저점이 함께 높아진다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q8_추세.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "구간 ①의 흐름",
                "answer": "횡보",
                "grading": {
                  "kind": "text",
                  "expected": "횡보",
                  "aliases": [
                    "횡보 구간",
                    "횡보 추세"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "구간 ②의 흐름",
                "answer": "상승 추세",
                "grading": {
                  "kind": "text",
                  "expected": "상승 추세",
                  "aliases": [
                    "상승",
                    "상승 구간"
                  ]
                }
              }
            ],
            "stem": "위 차트를 보고 빈칸을 채우시오."
          },
          {
            "id": "c08-B09",
            "order": 9,
            "points": 10,
            "text": "위 차트의 구간 ①에서 가격이 여러 번 멈춘 두 가격대의 이름을 쓰시오.\n(1) 10,000원 부근 (2) 9,000원 부근",
            "type": "multi",
            "lessons": [
              "8-3"
            ],
            "explanation": "10,000원 부근에서는 여러 번 올라가다 멈췄고, 9,000원 부근에서는 여러 번 내려가다 멈췄다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q8_추세.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "10,000원 부근",
                "answer": "저항",
                "grading": {
                  "kind": "text",
                  "expected": "저항",
                  "aliases": [
                    "저항선",
                    "저항 구간"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "9,000원 부근",
                "answer": "지지",
                "grading": {
                  "kind": "text",
                  "expected": "지지",
                  "aliases": [
                    "지지선",
                    "지지 구간"
                  ]
                }
              }
            ],
            "stem": "위 차트의 구간 ①에서 가격이 여러 번 멈춘 두 가격대의 이름을 쓰시오."
          },
          {
            "id": "c08-B10",
            "order": 10,
            "points": 10,
            "text": "위 차트를 보고 빈칸을 채우시오.\n(1) ①에서 ②로 넘어갈 때 거래량은 평소(30만 주 안팎)보다 많았는가, 적었는가\n(2) 구간 ②에서 가격은 20일 이동평균선의 위와 아래 중 주로 어디에 있는가",
            "type": "multi",
            "lessons": [
              "7-5",
              "8-2",
              "8-3"
            ],
            "explanation": "돌파 때 거래가 활발했지만, 거래량만으로는 앞으로의 방향을 알 수 없다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q8_추세.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "①에서 ②로 넘어갈 때 거래량은 평소(30만 주 안팎)보다 많았는가, 적었는가",
                "answer": "많았다 (가장 많은 날 약 100만 주)",
                "grading": {
                  "kind": "text",
                  "expected": "많았다",
                  "aliases": [
                    "많음",
                    "많다",
                    "증가",
                    "늘었다"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "구간 ②에서 가격은 20일 이동평균선의 위와 아래 중 주로 어디에 있는가",
                "answer": "위",
                "grading": {
                  "kind": "text",
                  "expected": "위",
                  "aliases": [
                    "위쪽",
                    "상단",
                    "이동평균선 위",
                    "20일 이동평균선 위"
                  ]
                }
              }
            ],
            "stem": "위 차트를 보고 빈칸을 채우시오."
          }
        ]
      }
    ]
  },
  "9": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c09-A01",
            "order": 1,
            "points": 10,
            "text": "다음 중 \"규칙\"이라 할 수 없는 것은?",
            "type": "choice",
            "lessons": [
              "9-1"
            ],
            "explanation": "규칙은 누가 적용해도 같은 결과가 나와야 한다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "20일 이동평균선이 60일선을 위로 뚫은 다음 날 산다"
              },
              {
                "id": "2",
                "text": "산 가격보다 10% 떨어지면 정리한다"
              },
              {
                "id": "3",
                "text": "한 종목에는 전체 금액의 10%까지만 넣는다"
              },
              {
                "id": "4",
                "text": "차트가 좋아 보이면 산다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c09-A02",
            "order": 2,
            "points": 10,
            "text": "규칙의 세 가지 구성 요소는?",
            "type": "choice",
            "lessons": [
              "9-1"
            ],
            "explanation": "언제 사나, 언제 파나, 얼마나 거나.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "진입 조건, 청산 조건, 포지션 크기"
              },
              {
                "id": "2",
                "text": "종목, 업종, 시장"
              },
              {
                "id": "3",
                "text": "승률, 손익비, 기댓값"
              },
              {
                "id": "4",
                "text": "매출, 이익, 현금흐름"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c09-A03",
            "order": 3,
            "points": 10,
            "text": "손절에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "9-2",
              "8-4"
            ],
            "explanation": "손절은 손실을 제한하려는 규칙이다. 갭 하락이나 유동성 부족으로 예정한 가격에 체결되지 않을 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "정한 가격에 반드시 팔린다"
              },
              {
                "id": "2",
                "text": "이익이 났을 때 정리하는 것이다"
              },
              {
                "id": "3",
                "text": "손실이 커지는 것을 줄이는 장치지만, 가격이 갑자기 크게 벌어지면 정한 가격보다 훨씬 낮게 팔릴 수 있다"
              },
              {
                "id": "4",
                "text": "손실을 완전히 없애 준다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c09-A04",
            "order": 4,
            "points": 10,
            "text": "익절에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "9-2"
            ],
            "explanation": "①은 손절이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "미리 정한 손실 수준에서 정리하는 것"
              },
              {
                "id": "2",
                "text": "미리 정한 이익 수준이나 조건에서 정리하는 것"
              },
              {
                "id": "3",
                "text": "한 번에 넣는 금액을 정하는 것"
              },
              {
                "id": "4",
                "text": "백테스트 기간을 나누는 것"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c09-A05",
            "order": 5,
            "points": 10,
            "text": "포지션 크기를 정하는 목적으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "9-2"
            ],
            "explanation": "포지션 크기를 제한하면 한 거래에서 판단이 틀려도 계좌 전체가 입는 손실을 줄일 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "수익을 최대로 키우려고"
              },
              {
                "id": "2",
                "text": "거래 수수료를 줄이려고"
              },
              {
                "id": "3",
                "text": "승률을 높이려고"
              },
              {
                "id": "4",
                "text": "한 번 틀려도 버틸 수 있게 하려고"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c09-A06",
            "order": 6,
            "points": 10,
            "text": "최대 낙폭(MDD)의 뜻은?",
            "type": "choice",
            "lessons": [
              "9-4"
            ],
            "explanation": "MDD는 이전 고점에서 이후 저점까지 하락한 비율 중 가장 큰 낙폭이다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "하루에 가장 크게 떨어진 폭"
              },
              {
                "id": "2",
                "text": "고점 대비 가장 크게 떨어진 폭"
              },
              {
                "id": "3",
                "text": "시작 금액 대비 마지막 금액의 차이"
              },
              {
                "id": "4",
                "text": "평균 손실"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c09-A07",
            "order": 7,
            "points": 10,
            "text": "지표상 싼 종목(낮은 PBR 등)의 특성을 기준으로 한 팩터는?",
            "type": "short",
            "lessons": [
              "9-6"
            ],
            "explanation": "가치 팩터는 PBR 등 가치 대비 가격이 낮은 종목의 공통 특성을 이용한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "가치 팩터",
              "aliases": [
                "value factor"
              ]
            },
            "answer": "가치 팩터"
          },
          {
            "id": "c09-A08",
            "order": 8,
            "points": 10,
            "text": "위 규칙 A의 결과에서 의심할 지점의 이름을 쓰시오.\n(1) \"지금 상장돼 있는 종목\"만 썼다\n(2) 조건 7개를 잘게 다듬고, 조건을 정한 기간에서 그대로 테스트했다\n(3) 거래가 11회뿐이다",
            "type": "multi",
            "lessons": [
              "9-5"
            ],
            "explanation": "현재 상장 종목만 포함하면 생존 편향, 같은 기간에 조건을 다듬고 검증하면 과최적화, 거래가 적으면 표본 부족 문제가 생긴다.",
            "explanationOrigin": "assistant_supplement",
            "image": "/quiz-images/Q9_백테스트.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "\"지금 상장돼 있는 종목\"만 썼다",
                "answer": "생존 편향",
                "grading": {
                  "kind": "text",
                  "expected": "생존 편향",
                  "aliases": [
                    "생존자 편향",
                    "survivorship bias"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "조건 7개를 잘게 다듬고, 조건을 정한 기간에서 그대로 테스트했다",
                "answer": "과최적화",
                "grading": {
                  "kind": "text",
                  "expected": "과최적화",
                  "aliases": [
                    "과적합",
                    "overfitting"
                  ]
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "거래가 11회뿐이다",
                "answer": "표본이 적음",
                "grading": {
                  "kind": "text",
                  "expected": "표본이 적음",
                  "aliases": [
                    "표본 부족",
                    "표본 수 부족",
                    "표본이 적다",
                    "표본 수가 적음"
                  ]
                }
              }
            ],
            "stem": "위 규칙 A의 결과에서 의심할 지점의 이름을 쓰시오."
          },
          {
            "id": "c09-A09",
            "order": 9,
            "points": 10,
            "text": "위 자료에서 평균 손실을 1로 두고 거래 1회당 기댓값을 구하시오. (소수점 둘째 자리)\n(1) 규칙 A (2) 규칙 B",
            "type": "multi",
            "lessons": [
              "9-3"
            ],
            "explanation": "0.73 × 0.8 − 0.27 × 1 = 0.314, 0.38 × 2.5 − 0.62 × 1 = 0.33",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q9_백테스트.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "규칙 A",
                "answer": "0.31",
                "grading": {
                  "kind": "number",
                  "expected": 0.31,
                  "unit": "",
                  "allowBareNumber": true,
                  "precision": 2
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "규칙 B",
                "answer": "0.33",
                "grading": {
                  "kind": "number",
                  "expected": 0.33,
                  "unit": "",
                  "allowBareNumber": true,
                  "precision": 2
                }
              }
            ],
            "stem": "위 자료에서 평균 손실을 1로 두고 거래 1회당 기댓값을 구하시오. (소수점 둘째 자리)"
          },
          {
            "id": "c09-A10",
            "order": 10,
            "points": 10,
            "text": "위 자료를 보고 빈칸을 채우시오.\n(1) 결과를 더 믿을 만한 규칙\n(2) 규칙 A의 표에서 '반영하지 않음'으로 적힌 항목의 이름",
            "type": "multi",
            "lessons": [
              "9-4",
              "9-5"
            ],
            "explanation": "빼지 않으면 결과가 실제보다 좋게 나온다. B는 표본 외 검증을 했고, 상장폐지 종목과 수수료·세금을 반영했다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q9_백테스트.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "결과를 더 믿을 만한 규칙",
                "answer": "규칙 B",
                "grading": {
                  "kind": "text",
                  "expected": "규칙 B",
                  "aliases": [
                    "B"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "규칙 A의 표에서 '반영하지 않음'으로 적힌 항목의 이름",
                "answer": "거래 비용",
                "grading": {
                  "kind": "text",
                  "expected": "거래 비용",
                  "aliases": [
                    "수수료 및 세금",
                    "수수료·세금",
                    "매매 비용"
                  ]
                }
              }
            ],
            "stem": "위 자료를 보고 빈칸을 채우시오."
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c09-B01",
            "order": 1,
            "points": 10,
            "text": "승률이 낮아도 전체로 이익이 날 수 있는 이유는?",
            "type": "choice",
            "lessons": [
              "9-3"
            ],
            "explanation": "예: 승률 40%, 손익비 3.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "손익비가 크면, 이길 때 버는 돈이 질 때 잃는 돈보다 훨씬 커서"
              },
              {
                "id": "2",
                "text": "거래 횟수가 적어서"
              },
              {
                "id": "3",
                "text": "손절을 하지 않아서"
              },
              {
                "id": "4",
                "text": "승률은 결과와 상관이 없어서"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c09-B02",
            "order": 2,
            "points": 10,
            "text": "백테스트에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "9-4"
            ],
            "explanation": "거래 수수료·세금을 빼야 실제와 가깝다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "앞으로의 수익을 보장하는 계산이다"
              },
              {
                "id": "2",
                "text": "실제 돈으로 거래해 보는 것이다"
              },
              {
                "id": "3",
                "text": "정한 규칙을 과거 데이터에 적용해 결과를 계산해 보는 것이다"
              },
              {
                "id": "4",
                "text": "수수료와 세금은 빼지 않는 것이 실제와 가깝다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c09-B03",
            "order": 3,
            "points": 10,
            "text": "지금 상장돼 있는 종목만 모아 과거 10년 백테스트를 했다. 해당하는 문제는?",
            "type": "choice",
            "lessons": [
              "9-5"
            ],
            "explanation": "상장폐지된 종목이 빠져 결과가 좋게 나올 수 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "과최적화"
              },
              {
                "id": "2",
                "text": "표본이 적음"
              },
              {
                "id": "3",
                "text": "거래 비용 누락"
              },
              {
                "id": "4",
                "text": "생존 편향"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c09-B04",
            "order": 4,
            "points": 10,
            "text": "1월 2일의 매매 판단에, 같은 해 3월에 공시된 전년도 12월 31일 기준 실적을 썼다. 해당하는 문제는?",
            "type": "choice",
            "lessons": [
              "9-5",
              "3-5"
            ],
            "explanation": "공시일이 판단 시점보다 뒤라면 그때는 알 수 없던 정보다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "미래 정보 사용"
              },
              {
                "id": "2",
                "text": "생존 편향"
              },
              {
                "id": "3",
                "text": "과최적화"
              },
              {
                "id": "4",
                "text": "표본이 적음"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c09-B05",
            "order": 5,
            "points": 10,
            "text": "과최적화를 보완하는 방법으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "9-5"
            ],
            "explanation": "①은 오히려 과최적화를 키운다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "조건을 더 세밀하게 다듬는다"
              },
              {
                "id": "2",
                "text": "거래 횟수를 줄인다"
              },
              {
                "id": "3",
                "text": "조건을 정한 기간과 다른 기간에서 다시 확인한다(표본 외 검증)"
              },
              {
                "id": "4",
                "text": "수익이 좋았던 기간만 고른다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c09-B06",
            "order": 6,
            "points": 10,
            "text": "팩터에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "9-6"
            ],
            "explanation": "팩터도 오랜 기간 성과가 나쁜 구간이 있다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "종목들의 수익률 차이를 설명하는 공통된 특성이다"
              },
              {
                "id": "2",
                "text": "검증된 팩터는 모든 기간에 좋은 성과를 낸다"
              },
              {
                "id": "3",
                "text": "종목을 특성으로 순위를 매겨 상위·하위 그룹의 성과를 비교해 검증한다"
              },
              {
                "id": "4",
                "text": "낮은 PBR 종목은 가치 팩터의 예다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c09-B07",
            "order": 7,
            "points": 10,
            "text": "평균 이익이 15만 원, 평균 손실이 5만 원이다. 손익비는?",
            "type": "short",
            "lessons": [
              "9-3"
            ],
            "explanation": "15 ÷ 5",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 3.0,
              "unit": "배",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "3"
          },
          {
            "id": "c09-B08",
            "order": 8,
            "points": 10,
            "text": "승률 40%, 평균 이익 30만 원, 평균 손실 10만 원인 규칙의 한 번 거래당 기댓값은?",
            "type": "short",
            "lessons": [
              "9-3"
            ],
            "explanation": "0.4 × 30만 − 0.6 × 10만",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": 6.0,
              "unit": "만원",
              "scaleToWon": 10000,
              "expectedWon": 60000.0,
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "+6만 원"
          },
          {
            "id": "c09-B09",
            "order": 9,
            "points": 10,
            "text": "계좌가 1,000만 원 → 1,500만 원(고점) → 900만 원 → 1,200만 원으로 움직였다. 최대 낙폭(MDD)은?",
            "type": "short",
            "lessons": [
              "9-4"
            ],
            "explanation": "(900 − 1,500) ÷ 1,500. 시작 금액이 아니라 고점 기준이다.",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": -40.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "−40%"
          },
          {
            "id": "c09-B10",
            "order": 10,
            "points": 10,
            "text": "최근 많이 오른 종목이 갖는 특성을 기준으로 한 팩터는?",
            "type": "short",
            "lessons": [
              "9-6"
            ],
            "explanation": "모멘텀 팩터는 최근 상대적으로 높은 수익률을 보인 종목의 특성을 기준으로 한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "모멘텀 팩터",
              "aliases": [
                "momentum factor"
              ]
            },
            "answer": "모멘텀 팩터"
          }
        ]
      }
    ]
  },
  "10": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c10-A01",
            "order": 1,
            "points": 10,
            "text": "기준금리에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "10-1"
            ],
            "explanation": "기준금리는 중앙은행이 통화정책을 위해 정하며 여러 시장 금리에 영향을 준다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "중앙은행(한국은행)이 정하는 금리로, 시장 금리 전체에 영향을 준다"
              },
              {
                "id": "2",
                "text": "각 은행이 따로 정하는 예금 금리다"
              },
              {
                "id": "3",
                "text": "주식시장에서 정해지는 금리다"
              },
              {
                "id": "4",
                "text": "기업이 직접 정하는 대출 금리다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c10-A02",
            "order": 2,
            "points": 10,
            "text": "금리가 오를 때의 영향으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "10-1"
            ],
            "explanation": "금리가 오르면 이자 부담이 커지고, 부채가 많은 기업일수록 영향이 크다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "예금·채권의 매력이 커져 주식으로 오는 돈이 줄 수 있다"
              },
              {
                "id": "2",
                "text": "미래 이익을 현재 가치로 낮게 평가하게 된다"
              },
              {
                "id": "3",
                "text": "부채가 많은 기업일수록 이자 부담이 줄어든다"
              },
              {
                "id": "4",
                "text": "성장주에 더 큰 영향을 줄 수 있다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c10-A03",
            "order": 3,
            "points": 10,
            "text": "물가가 오를 때 기업 사이에 차이가 커지는 기준은?",
            "type": "choice",
            "lessons": [
              "10-2"
            ],
            "explanation": "원가 상승을 판매가격에 반영할 수 있는 기업은 이익률 하락을 줄일 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "원가 상승을 가격에 반영할 수 있는지"
              },
              {
                "id": "2",
                "text": "상장된 시장이 어디인지"
              },
              {
                "id": "3",
                "text": "발행 주식 수가 많은지"
              },
              {
                "id": "4",
                "text": "주가가 높은지"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c10-A04",
            "order": 4,
            "points": 10,
            "text": "수출 기업인데도 원화 약세로 이익이 늘어나는 효과가 작을 수 있는 경우는?",
            "type": "choice",
            "lessons": [
              "10-3"
            ],
            "explanation": "원화 약세로 수출대금의 원화 환산액이 커져도 수입 원가 상승이나 환헤지로 효과가 줄어들 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "수출 비중이 클 때"
              },
              {
                "id": "2",
                "text": "원재료를 수입하거나, 환율 변동에 미리 대비(환헤지)해 두었을 때"
              },
              {
                "id": "3",
                "text": "코스피에 상장돼 있을 때"
              },
              {
                "id": "4",
                "text": "배당을 많이 줄 때"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c10-A05",
            "order": 5,
            "points": 10,
            "text": "경기 순환의 순서로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "10-4"
            ],
            "explanation": "이 문항의 경기순환 모형은 회복, 확장, 후퇴, 침체 순으로 이어진다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "확장 → 회복 → 침체 → 후퇴"
              },
              {
                "id": "2",
                "text": "침체 → 확장 → 회복 → 후퇴"
              },
              {
                "id": "3",
                "text": "후퇴 → 확장 → 침체 → 회복"
              },
              {
                "id": "4",
                "text": "회복 → 확장 → 후퇴 → 침체"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c10-A06",
            "order": 6,
            "points": 10,
            "text": "경기 국면을 네 가지로 나누는 다른 방법에서 쓰는 두 축은?",
            "type": "choice",
            "lessons": [
              "10-4"
            ],
            "explanation": "성장↑물가↓ / 성장↑물가↑ / 성장↓물가↑ / 성장↓물가↓",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "성장과 물가"
              },
              {
                "id": "2",
                "text": "금리와 환율"
              },
              {
                "id": "3",
                "text": "주가와 거래량"
              },
              {
                "id": "4",
                "text": "수출과 수입"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c10-A07",
            "order": 7,
            "points": 10,
            "text": "원/달러 환율이 오르는 것은 원화의 강세와 약세 중 어느 쪽인가?",
            "type": "short",
            "lessons": [
              "10-3"
            ],
            "explanation": "달러를 사는 데 더 많은 원화가 필요해지므로 원화 약세에 해당한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "약세",
              "aliases": [
                "원화 약세"
              ]
            },
            "answer": "약세"
          },
          {
            "id": "c10-A08",
            "order": 8,
            "points": 10,
            "text": "위 브리핑을 보고 빈칸을 채우시오.\n(1) 기준금리는 몇 %에서 몇 %로 바뀌었는가\n(2) 환율 변화로 본 원화의 방향(강세 또는 약세)\n(3) 물가 상승률이 높은 상태로 이어질 때, 중앙은행이 금리를 올릴 가능성은 커지는가, 작아지는가",
            "type": "multi",
            "lessons": [
              "10-1",
              "10-2",
              "10-3"
            ],
            "explanation": "원/달러 환율 1,300원 → 1,420원으로 상승. 물가가 높으면 중앙은행이 금리를 올릴 가능성이 커진다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q10_브리핑.png",
            "fields": [
              {
                "id": "1a",
                "sourcePart": 1,
                "label": "변경 전 기준금리",
                "answer": "3.00%",
                "grading": {
                  "kind": "number",
                  "expected": 3.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "1b",
                "sourcePart": 1,
                "label": "변경 후 기준금리",
                "answer": "3.50%",
                "grading": {
                  "kind": "number",
                  "expected": 3.5,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "환율 변화로 본 원화의 방향(강세 또는 약세)",
                "answer": "약세",
                "grading": {
                  "kind": "text",
                  "expected": "약세",
                  "aliases": [
                    "원화 약세"
                  ]
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "물가 상승률이 높은 상태로 이어질 때, 중앙은행이 금리를 올릴 가능성은 커지는가, 작아지는가",
                "answer": "커진다",
                "grading": {
                  "kind": "text",
                  "expected": "커진다",
                  "aliases": [
                    "커짐",
                    "증가",
                    "높아진다",
                    "커진다"
                  ]
                }
              }
            ],
            "stem": "위 브리핑을 보고 빈칸을 채우시오."
          },
          {
            "id": "c10-A09",
            "order": 9,
            "points": 10,
            "text": "위 브리핑 상황에서 보기 중 하나씩 고르시오.\n보기: 은행 / 수출 반도체 / 원재료 수입 식품 / 부채 많은 건설 / 성장 소프트웨어\n(1) 금리 인상으로 이익이 늘 수 있는 업종\n(2) 원화 약세로 원가 부담이 커지는 업종\n(3) 금리 인상과 경기 둔화가 모두 불리한 업종",
            "type": "match",
            "lessons": [
              "10-1",
              "10-3",
              "10-5"
            ],
            "explanation": "은행은 금리 상승으로 이자 마진이 개선될 수 있고, 수입 식품업은 환율로 원가 부담이 커질 수 있으며, 부채가 많은 건설업은 이자 부담과 경기 둔화의 영향을 받을 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "image": "/quiz-images/Q10_브리핑.png",
            "choices": [
              {
                "id": "은행",
                "text": "은행"
              },
              {
                "id": "수출 반도체",
                "text": "수출 반도체"
              },
              {
                "id": "원재료 수입 식품",
                "text": "원재료 수입 식품"
              },
              {
                "id": "부채 많은 건설",
                "text": "부채 많은 건설"
              },
              {
                "id": "성장 소프트웨어",
                "text": "성장 소프트웨어"
              }
            ],
            "pairs": [
              {
                "label": "금리 인상으로 이익이 늘 수 있는 업종",
                "answer": "은행"
              },
              {
                "label": "원화 약세로 원가 부담이 커지는 업종",
                "answer": "원재료 수입 식품"
              },
              {
                "label": "금리 인상과 경기 둔화가 모두 불리한 업종",
                "answer": "부채 많은 건설"
              }
            ],
            "stem": "위 브리핑 상황에서 보기 중 하나씩 고르시오."
          },
          {
            "id": "c10-A10",
            "order": 10,
            "points": 10,
            "text": "9번의 보기에서 하나씩 고르시오.\n(1) 원화 약세는 유리하지만 경기 둔화는 불리해 영향이 엇갈리는 업종\n(2) 먼 미래 이익을 현재 가치로 낮게 평가하게 돼 가격이 크게 흔들리는 업종",
            "type": "match",
            "lessons": [
              "10-1",
              "10-3",
              "10-5"
            ],
            "explanation": "반도체도 원재료를 수입하거나 환헤지를 했다면 환율 효과는 작아진다.",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q10_브리핑.png",
            "choices": [
              {
                "id": "은행",
                "text": "은행"
              },
              {
                "id": "수출 반도체",
                "text": "수출 반도체"
              },
              {
                "id": "원재료 수입 식품",
                "text": "원재료 수입 식품"
              },
              {
                "id": "부채 많은 건설",
                "text": "부채 많은 건설"
              },
              {
                "id": "성장 소프트웨어",
                "text": "성장 소프트웨어"
              }
            ],
            "pairs": [
              {
                "label": "원화 약세는 유리하지만 경기 둔화는 불리해 영향이 엇갈리는 업종",
                "answer": "수출 반도체"
              },
              {
                "label": "먼 미래 이익을 현재 가치로 낮게 평가하게 돼 가격이 크게 흔들리는 업종",
                "answer": "성장 소프트웨어"
              }
            ],
            "stem": "9번의 보기에서 하나씩 고르시오."
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c10-B01",
            "order": 1,
            "points": 10,
            "text": "금리가 오를 때 더 큰 영향을 받기 쉬운 주식은?",
            "type": "choice",
            "lessons": [
              "10-1",
              "6-5"
            ],
            "explanation": "먼 미래 이익에 대한 의존도가 높은 기업은 할인율 상승의 영향을 크게 받을 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "이익이 지금 대부분 나오는 기업의 주식"
              },
              {
                "id": "2",
                "text": "먼 미래 이익의 비중이 큰 성장주"
              },
              {
                "id": "3",
                "text": "부채가 없는 경기 방어 업종의 주식"
              },
              {
                "id": "4",
                "text": "금리와 상관없는 주식"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c10-B02",
            "order": 2,
            "points": 10,
            "text": "물가 상승률이 높게 나왔다는 뉴스가 나왔을 때 이어서 예상할 수 있는 흐름은?",
            "type": "choice",
            "lessons": [
              "10-2"
            ],
            "explanation": "물가 상승세를 억제하기 위해 중앙은행이 금리를 인상할 가능성이 커질 수 있다. 실제 결정은 다른 경제 여건도 고려한다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "중앙은행이 금리를 내릴 가능성이 커진다"
              },
              {
                "id": "2",
                "text": "환율이 반드시 내려간다"
              },
              {
                "id": "3",
                "text": "모든 기업의 이익이 같이 늘어난다"
              },
              {
                "id": "4",
                "text": "중앙은행이 금리를 올릴 가능성이 커진다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c10-B03",
            "order": 3,
            "points": 10,
            "text": "원/달러 환율이 오를 때(원화 약세)의 영향으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "10-3"
            ],
            "explanation": "원화 강세면 반대 방향이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "수출 기업의 원화 환산 매출이 줄어든다"
              },
              {
                "id": "2",
                "text": "수출 기업과 수입 기업 모두 유리해진다"
              },
              {
                "id": "3",
                "text": "수출 기업의 원화 환산 매출이 늘고, 원자재 수입 기업은 원가 부담이 커진다"
              },
              {
                "id": "4",
                "text": "외국인 투자자의 매매와는 관계없다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c10-B04",
            "order": 4,
            "points": 10,
            "text": "경기 국면에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "10-4"
            ],
            "explanation": "경기지표에는 시차가 있고 경제 상황도 변하므로 국면을 사전에 정확히 예측하기 어렵다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "다음 국면을 정확히 맞힐 수 있다"
              },
              {
                "id": "2",
                "text": "국면은 한 번 정해지면 바뀌지 않는다"
              },
              {
                "id": "3",
                "text": "국면을 미리 정확히 맞히기는 어렵다"
              },
              {
                "id": "4",
                "text": "모든 업종이 같은 국면에서 같은 영향을 받는다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c10-B05",
            "order": 5,
            "points": 10,
            "text": "다음 중 경기 방어 업종은?",
            "type": "choice",
            "lessons": [
              "10-5"
            ],
            "explanation": "경기 방어 업종: 필수소비재, 통신, 전력·가스 등.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "반도체"
              },
              {
                "id": "2",
                "text": "통신"
              },
              {
                "id": "3",
                "text": "철강"
              },
              {
                "id": "4",
                "text": "건설"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c10-B06",
            "order": 6,
            "points": 10,
            "text": "금리 상승기에 오히려 이익이 늘 수 있는 업종은?",
            "type": "choice",
            "lessons": [
              "10-5"
            ],
            "explanation": "은행은 대출 금리와 조달 금리의 차이가 확대되면 이익이 늘 수 있다. 항상 그런 것은 아니다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "건설"
              },
              {
                "id": "2",
                "text": "자동차"
              },
              {
                "id": "3",
                "text": "성장 소프트웨어"
              },
              {
                "id": "4",
                "text": "은행"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c10-B07",
            "order": 7,
            "points": 10,
            "text": "한국의 기준금리를 정하는 기관은?",
            "type": "short",
            "lessons": [
              "10-1"
            ],
            "explanation": "한국은행 금융통화위원회가 기준금리를 결정한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "한국은행",
              "aliases": [
                "한국은행 금융통화위원회",
                "금융통화위원회",
                "BOK"
              ]
            },
            "answer": "한국은행"
          },
          {
            "id": "c10-B08",
            "order": 8,
            "points": 10,
            "text": "물가 상승률을 측정할 때 쓰는 소비자물가지수의 영문 약어는?",
            "type": "short",
            "lessons": [
              "10-2"
            ],
            "explanation": "CPI는 Consumer Price Index의 약어로 소비자물가지수를 뜻한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "CPI",
              "aliases": [
                "Consumer Price Index"
              ]
            },
            "answer": "CPI"
          },
          {
            "id": "c10-B09",
            "order": 9,
            "points": 10,
            "text": "경기에 따라 이익이 크게 변하는 업종(반도체, 철강·화학, 자동차, 건설 등)을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "10-5"
            ],
            "explanation": "경기 민감 업종은 경기의 확장과 둔화에 따라 수요와 이익이 크게 변할 수 있는 업종이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "경기 민감 업종",
              "aliases": [
                "경기민감주",
                "경기 민감 산업"
              ]
            },
            "answer": "경기 민감 업종"
          },
          {
            "id": "c10-B10",
            "order": 10,
            "points": 10,
            "text": "수출 기업이 환율 변동에 미리 대비해 두는 것을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "10-3"
            ],
            "explanation": "환헤지는 환율 변화로 인한 손실 위험을 줄이기 위해 미리 대비하는 방법이다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "환헤지",
              "aliases": [
                "환율 헤지",
                "환 헷지",
                "환헤징"
              ]
            },
            "answer": "환헤지"
          }
        ]
      }
    ]
  },
  "11": {
    "version": "2-11.v1",
    "passScore": 70,
    "sets": [
      {
        "id": "A",
        "questions": [
          {
            "id": "c11-A01",
            "order": 1,
            "points": 10,
            "text": "여러 종목에 나눠 담아 줄일 수 있는 위험은?",
            "type": "choice",
            "lessons": [
              "11-1"
            ],
            "explanation": "서로 다른 기업에 투자하면 특정 기업에 문제가 생겼을 때의 개별 위험을 줄일 수 있다. 시장 전체 위험은 남는다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "시장 위험"
              },
              {
                "id": "2",
                "text": "금리 위험"
              },
              {
                "id": "3",
                "text": "개별 위험"
              },
              {
                "id": "4",
                "text": "환율 위험"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c11-A02",
            "order": 2,
            "points": 10,
            "text": "같은 업종 5종목으로 바구니를 채웠을 때의 평가로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "11-2"
            ],
            "explanation": "같은 업종 기업들은 공통된 요인에 영향을 받을 수 있어 종목 수가 많아도 분산 효과가 제한될 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "종목이 5개라 분산이 충분하다"
              },
              {
                "id": "2",
                "text": "시장 위험이 사라진다"
              },
              {
                "id": "3",
                "text": "리밸런싱이 필요 없다"
              },
              {
                "id": "4",
                "text": "상관관계가 높아 종목 수에 비해 분산 효과가 작다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c11-A03",
            "order": 3,
            "points": 10,
            "text": "위기 때 자산들의 움직임에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "11-2"
            ],
            "explanation": "시장 위기에는 자산이 함께 하락하는 경향이 커질 수 있어 평소의 분산 효과가 약해질 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "상관관계가 −1이 된다"
              },
              {
                "id": "2",
                "text": "평소보다 함께 떨어지는 경향이 있다"
              },
              {
                "id": "3",
                "text": "경기 방어 업종은 항상 오른다"
              },
              {
                "id": "4",
                "text": "분산 효과가 더 커진다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c11-A04",
            "order": 4,
            "points": 10,
            "text": "자산 배분에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "11-4"
            ],
            "explanation": "11-1의 분산을 자산 단위로 넓힌 것이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "주식, 채권, 현금, 금처럼 성격이 다른 자산에 돈을 나눠 담는 것"
              },
              {
                "id": "2",
                "text": "한 업종 안에서 종목을 여러 개 고르는 것"
              },
              {
                "id": "3",
                "text": "시가총액이 큰 종목만 담는 것"
              },
              {
                "id": "4",
                "text": "한 종목에 돈을 모두 넣는 것"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c11-A05",
            "order": 5,
            "points": 10,
            "text": "경제 성장이 예상보다 약할 때 나타나기 쉬운 일로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "11-4"
            ],
            "explanation": "어느 자산이 어느 국면에 강한지는 시기와 나라마다 다르다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "주식과 채권이 모두 크게 오른다"
              },
              {
                "id": "2",
                "text": "금리가 오르면서 채권이 약해진다"
              },
              {
                "id": "3",
                "text": "기업 이익이 늘어 주식이 강해진다"
              },
              {
                "id": "4",
                "text": "기업 이익이 줄어 주식은 약해지기 쉽고, 금리가 내려가면서 채권은 득을 보기도 한다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c11-A06",
            "order": 6,
            "points": 10,
            "text": "물가가 예상보다 크게 오를 때에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "11-4",
              "11-2"
            ],
            "explanation": "물가 충격과 금리 상승은 주식과 일반 채권 가격을 함께 압박할 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "주식과 채권이 반대로 움직여 바구니가 항상 안전하다"
              },
              {
                "id": "2",
                "text": "주식과 일반 채권이 함께 약해질 수 있어, 주식·채권만 나눠 담은 바구니도 함께 떨어질 수 있다"
              },
              {
                "id": "3",
                "text": "채권만 오른다"
              },
              {
                "id": "4",
                "text": "자산 배분과는 관계가 없다"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c11-A07",
            "order": 7,
            "points": 10,
            "text": "상위 1–2종목의 비중이 지나치게 큰 상태를 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "11-3"
            ],
            "explanation": "일부 종목의 비중이 지나치게 커져 해당 종목의 변화가 전체 성과에 큰 영향을 주는 상태다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "종목 쏠림",
              "aliases": [
                "종목 집중"
              ]
            },
            "answer": "종목 쏠림"
          },
          {
            "id": "c11-A08",
            "order": 8,
            "points": 10,
            "text": "A와 B를 500만 원씩 담았다. 얼마 뒤 A는 900만 원, B는 600만 원이 됐다.\n(1) 지금 A의 비중 (2) 50:50으로 되돌리기 위해 A에서 줄여야 할 금액",
            "type": "multi",
            "lessons": [
              "11-3",
              "11-6"
            ],
            "explanation": "전체 1,500만 원의 절반은 750만 원",
            "explanationOrigin": "source",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "지금 A의 비중",
                "answer": "60%",
                "grading": {
                  "kind": "number",
                  "expected": 60.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "50:50으로 되돌리기 위해 A에서 줄여야 할 금액",
                "answer": "150만 원",
                "grading": {
                  "kind": "number",
                  "expected": 150.0,
                  "unit": "만원",
                  "scaleToWon": 10000,
                  "expectedWon": 1500000.0,
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "A와 B를 500만 원씩 담았다. 얼마 뒤 A는 900만 원, B는 600만 원이 됐다."
          },
          {
            "id": "c11-A09",
            "order": 9,
            "points": 10,
            "text": "주식 50% / 채권 40% / 현금 10%인 바구니에서 주식 −20%, 채권 +5%, 현금 0%라면 바구니 전체의 수익률은?",
            "type": "short",
            "lessons": [
              "11-4"
            ],
            "explanation": "0.5 × (−20) + 0.4 × 5 + 0.1 × 0",
            "explanationOrigin": "source",
            "grading": {
              "kind": "number",
              "expected": -8.0,
              "unit": "%",
              "allowBareNumber": true,
              "precision": null
            },
            "answer": "−8%"
          },
          {
            "id": "c11-A10",
            "order": 10,
            "points": 10,
            "text": "고점 대비 가장 크게 떨어진 폭으로, \"최악의 경우 얼마나 견뎌야 했나\"를 보여주는 지표의 영문 약어는?",
            "type": "short",
            "lessons": [
              "11-5"
            ],
            "explanation": "MDD는 이전 고점부터 이후 저점까지 가장 큰 낙폭을 나타낸다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "MDD",
              "aliases": [
                "Maximum Drawdown"
              ]
            },
            "answer": "MDD"
          }
        ]
      },
      {
        "id": "B",
        "questions": [
          {
            "id": "c11-B01",
            "order": 1,
            "points": 10,
            "text": "바구니가 반도체, 철강, 자동차, 건설 종목 하나씩으로 같은 비중이다. 가장 알맞은 진단은?",
            "type": "choice",
            "lessons": [
              "11-3",
              "10-5"
            ],
            "explanation": "동일 비중이라 종목 쏠림이 아니고, 업종도 서로 다르다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "종목 쏠림"
              },
              {
                "id": "2",
                "text": "업종 쏠림"
              },
              {
                "id": "3",
                "text": "국면 쏠림 — 모두 경기 민감 업종이라 같은 국면에 함께 약하다"
              },
              {
                "id": "4",
                "text": "쏠림 없음"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c11-B02",
            "order": 2,
            "points": 10,
            "text": "국면을 예상해 비중을 바꾸는 방식의 약점으로 알맞은 것은?",
            "type": "choice",
            "lessons": [
              "11-4"
            ],
            "explanation": "국면 판단이 틀리면 잘못된 비중 변경과 그에 따른 거래 비용이 발생할 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "어느 국면에서도 크게 벌 수 없다"
              },
              {
                "id": "2",
                "text": "비중을 한 번도 바꾸지 않는다"
              },
              {
                "id": "3",
                "text": "국면은 지나고 나서야 분명해지는 경우가 많고, 틀리면 거래 비용까지 더해진다"
              },
              {
                "id": "4",
                "text": "리밸런싱을 할 수 없다"
              }
            ],
            "answer": "3"
          },
          {
            "id": "c11-B03",
            "order": 3,
            "points": 10,
            "text": "어느 국면이 와도 버티도록 미리 나눠 두는 방식에 대한 설명으로 옳은 것은?",
            "type": "choice",
            "lessons": [
              "11-4"
            ],
            "explanation": "여러 국면에 대응할 자산을 미리 나누면 특정 국면에 대한 의존을 낮출 수 있지만 한 자산에 집중할 때의 상승 폭은 제한될 수 있다.",
            "explanationOrigin": "assistant_supplement",
            "choices": [
              {
                "id": "1",
                "text": "국면을 맞히려 하지 않는 대신, 한 국면에서 크게 벌기도 어렵다"
              },
              {
                "id": "2",
                "text": "국면을 정확히 맞혀야 효과가 있다"
              },
              {
                "id": "3",
                "text": "비중이 흐트러져도 다시 맞추지 않는다"
              },
              {
                "id": "4",
                "text": "주식만 담는 방식이다"
              }
            ],
            "answer": "1"
          },
          {
            "id": "c11-B04",
            "order": 4,
            "points": 10,
            "text": "리밸런싱에 대한 설명으로 옳지 않은 것은?",
            "type": "choice",
            "lessons": [
              "11-6"
            ],
            "explanation": "오른 종목의 커진 비중을 원래대로 줄이는 방향이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "처음 정한 비중으로 되돌리는 것이다"
              },
              {
                "id": "2",
                "text": "정기적으로, 또는 비중이 일정 범위를 벗어났을 때 할 수 있다"
              },
              {
                "id": "3",
                "text": "거래 비용이 생긴다는 점도 함께 고려한다"
              },
              {
                "id": "4",
                "text": "많이 오른 종목의 비중을 더 키워 수익을 늘리는 것이다"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c11-B05",
            "order": 5,
            "points": 10,
            "text": "4주 뒤 회고에서 중심에 두고 봐야 하는 것은?",
            "type": "choice",
            "lessons": [
              "11-7"
            ],
            "explanation": "결과보다 판단 과정을 보는 것이 운과 실력을 구분하는 연습이다.",
            "explanationOrigin": "source",
            "choices": [
              {
                "id": "1",
                "text": "주가가 올랐는지 내렸는지"
              },
              {
                "id": "2",
                "text": "판단 과정이 맞았는지"
              },
              {
                "id": "3",
                "text": "다른 사람보다 수익률이 높았는지"
              },
              {
                "id": "4",
                "text": "거래 횟수"
              }
            ],
            "answer": "2"
          },
          {
            "id": "c11-B06",
            "order": 6,
            "points": 10,
            "text": "위 바구니에 있는 쏠림을 모두 고른 것은?",
            "type": "choice",
            "lessons": [
              "11-3"
            ],
            "explanation": "상위 2종목 55%(종목), 반도체 55%(업종), 경기 민감 업종 95%(국면).",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q11_바구니.png",
            "choices": [
              {
                "id": "1",
                "text": "종목 쏠림만"
              },
              {
                "id": "2",
                "text": "종목 쏠림과 업종 쏠림"
              },
              {
                "id": "3",
                "text": "업종 쏠림과 국면 쏠림"
              },
              {
                "id": "4",
                "text": "종목 쏠림, 업종 쏠림, 국면 쏠림 모두"
              }
            ],
            "answer": "4"
          },
          {
            "id": "c11-B07",
            "order": 7,
            "points": 10,
            "text": "주식 종목을 아무리 많이 나눠 담아도 남는, 시장 전체가 함께 떨어지는 위험을 무엇이라 하는가?",
            "type": "short",
            "lessons": [
              "11-1"
            ],
            "explanation": "시장 위험은 시장 전체에 영향을 주는 요인으로 종목 분산만으로 제거하기 어렵다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "시장 위험",
              "aliases": [
                "체계적 위험",
                "시장 리스크",
                "systematic risk"
              ]
            },
            "answer": "시장 위험"
          },
          {
            "id": "c11-B08",
            "order": 8,
            "points": 10,
            "text": "두 자산이 함께 움직이는 정도(상관관계)가 가질 수 있는 값의 범위는?",
            "type": "short",
            "lessons": [
              "11-2"
            ],
            "explanation": "상관계수는 −1에서 +1 사이이며, −1은 완전한 반대 방향, +1은 완전히 같은 방향의 선형 관계를 뜻한다.",
            "explanationOrigin": "assistant_supplement",
            "grading": {
              "kind": "text",
              "expected": "−1부터 +1까지",
              "aliases": [
                "-1~+1",
                "-1~1",
                "-1에서 1",
                "-1에서 +1",
                "-1부터 1까지",
                "-1부터 1",
                "-1부터 +1",
                "-1에서 1까지",
                "-1 ~ 1",
                "[-1,1]",
                "-1, +1",
                "-1,1"
              ]
            },
            "answer": "−1부터 +1까지"
          },
          {
            "id": "c11-B09",
            "order": 9,
            "points": 10,
            "text": "위 바구니를 보고 빈칸을 채우시오.\n(1) 상위 2종목의 비중 합\n(2) 반도체 업종의 비중\n(3) 경기 민감 업종(반도체·자동차·철강·건설) 비중의 합",
            "type": "multi",
            "lessons": [
              "11-3"
            ],
            "explanation": "35 + 20, 35 + 20 + 15 + 15 + 10",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q11_바구니.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "상위 2종목의 비중 합",
                "answer": "55%",
                "grading": {
                  "kind": "number",
                  "expected": 55.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "반도체 업종의 비중",
                "answer": "55%",
                "grading": {
                  "kind": "number",
                  "expected": 55.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              },
              {
                "id": "3",
                "sourcePart": 3,
                "label": "경기 민감 업종(반도체·자동차·철강·건설) 비중의 합",
                "answer": "95%",
                "grading": {
                  "kind": "number",
                  "expected": 95.0,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": null
                }
              }
            ],
            "stem": "위 바구니를 보고 빈칸을 채우시오."
          },
          {
            "id": "c11-B10",
            "order": 10,
            "points": 10,
            "text": "위 바구니를 보고 빈칸을 채우시오.\n(1) 경기가 좋아질 때와 나빠질 때 중, 이 바구니가 특히 약한 때\n(2) 하늘반도체만 50% 오르고 나머지는 그대로라면 하늘반도체의 비중(소수점 첫째 자리)",
            "type": "multi",
            "lessons": [
              "11-3",
              "11-6",
              "10-5"
            ],
            "explanation": "경기 민감 업종이 95%라 경기가 나빠질 때 함께 약하다. 350만 → 525만, 전체 1,175만, 525 ÷ 1,175 ≈ 0.447",
            "explanationOrigin": "source",
            "image": "/quiz-images/Q11_바구니.png",
            "fields": [
              {
                "id": "1",
                "sourcePart": 1,
                "label": "경기가 좋아질 때와 나빠질 때 중, 이 바구니가 특히 약한 때",
                "answer": "나빠질 때",
                "grading": {
                  "kind": "text",
                  "expected": "나빠질 때",
                  "aliases": [
                    "경기 둔화",
                    "경기 침체",
                    "불황",
                    "경기가 나빠질 때"
                  ]
                }
              },
              {
                "id": "2",
                "sourcePart": 2,
                "label": "하늘반도체만 50% 오르고 나머지는 그대로라면 하늘반도체의 비중(소수점 첫째 자리)",
                "answer": "44.7%",
                "grading": {
                  "kind": "number",
                  "expected": 44.7,
                  "unit": "%",
                  "allowBareNumber": true,
                  "precision": 1
                }
              }
            ],
            "stem": "위 바구니를 보고 빈칸을 채우시오."
          }
        ]
      }
    ]
  }
}

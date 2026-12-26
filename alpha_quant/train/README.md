# 학과 서버 학습 패키지 (퀀트 2인 메타 라벨링)

학과 서버 규정: AI 학습·추론 전용. 웹·DB·Docker·배포 없이 **파이썬 파일 입출력**만 쓴다.

## 들어 있는 것
| 파일 | 내용 |
|---|---|
| `train_meta.py` | 학습·평가 스크립트 (`--task dennis` / `--task asness`) |
| `dennis_meta.parquet` | 데니스 학습 데이터: 규칙 조건 충족 1건 = 1행, 특징 X + 라벨 y(비용 차감 순손익>0) |
| `asness_meta.parquet` | 애스니스 학습 데이터: 종목×월말 1행, 특징 X + 라벨 y(다음 달 수익률>그 달 중앙값) |
| `requirements.txt` | pandas, numpy, pyarrow, scikit-learn, lightgbm |
| `run_server.sh` | 설치된 패키지 확인 후 3가지 학습을 차례로 실행 (가상환경 없음, 스레드 4개) |

## 실행
```bash
# PC(문서\alpha_quant)에서 한 번에: 업로드 → 서버 학습 → 결과 회수
python run_train_server.py      # 서버 <GPU-SERVER>, 계정 YOUR_ID, 포트 22 기본값
```
- 학과 가이드 준수: 가상환경 금지(설치된 pip 패키지 사용, 없으면 서버관리 학생에게 요청), 할당 GPU 0번, 끝나면 프로세스 자동 종료.
- LightGBM·로지스틱은 CPU 모델이다. 스레드 4개 + nice로 3개 학습 합계 수 분 안에 끝난다. 가이드의 "CPU 부하 금지"를 고려해 실행 전 조교에게 알린다. GPU는 쓰지 않음(Transformer 비교는 확장).

## 결과 파일 (results/<task>/)
- `metrics_by_fold.csv`: 워크포워드 회차별 PR-AUC·ROC-AUC·Brier (LightGBM vs 로지스틱)
- `strategy_ab.csv`: A(규칙 그대로) vs B(규칙+필터) 회차별 비교
- `feature_importance.csv`: 특징 중요도(gain, SHAP 평균)
- `calibration.csv`: 점수 10구간별 실제 양성 비율 (보정 전이므로 '확률' 표기 금지)
- `summary.json`, `lgbm_fold*.txt`(모델), `test_predictions.parquet`

## 검증 방식
확장창 워크포워드(학습 ~T-2 / 검증 T-1 / 테스트 T), purge(다음 구간까지 이어지는 거래 제거) + embargo 20거래일. 하이퍼파라미터는 검증 구간으로만 고르고 테스트는 회차당 한 번만 본다.

예측 점수는 관리자 화면 전용이다. 사용자 화면(데스크톱 앱)에는 규칙 조건 충족 여부와 과거 사례 통계만 보여 준다.

# alpha_quant — 퀀트 2인 연구 코드

리처드 데니스(터틀 시스템 1, 한국 주식·매수 전용 각색)와 클리프 애스니스(가치·모멘텀 팩터)의 규칙을 한국 주식에 재현하고, 규칙 신호를 걸러 내는 메타 라벨링 모델을 학습·평가한 코드입니다. 학습은 학과 GPU 서버에서, 데이터 수집은 PC에서 했습니다.

| 경로 | 내용 |
|---|---|
| `collect_dart_pc.py`, `collect_krx_pc.py` | OpenDART 재무, KRX PBR·시가총액 수집 (인증키·비밀번호는 실행 중 입력) |
| `weekly/src/` | 일봉 수집(네이버), 데니스 규칙·라벨 생성, 애스니스 팩터, 거래비용 |
| `train/` | LightGBM·로지스틱 회귀 메타 라벨링 학습·평가 (`train_meta.py`, 확장창 워크포워드 7회, purge+embargo 20거래일) |
| `deep/` | MLP·LSTM·Transformer 비교 학습 (`train_deep.py`, PyTorch, GPU) |
| `results/lgbm/`, `results/deep/` | 회차별 PR-AUC, 규칙 vs 규칙+필터 성과(`strategy_ab.csv`), 특징 중요도(SHAP) |
| `weekly/server/` | 주간 점수 계산, numpy만으로 LightGBM 모델을 읽는 경량 추론 모듈(`lgbm_lite.py`), 학습된 모델 파일 |
| `run_train_server.py`, `run_deep_server.py`, `weekly_pc.py` | PC → 학과 서버 업로드·실행·결과 회수 (서버 계정은 실행 중 입력) |

학습 데이터(parquet)는 용량 때문에 넣지 않았습니다. `weekly/src/` 스크립트로 다시 만들 수 있습니다. 모든 성과는 과거 가상 시뮬레이션이며 미래 수익을 보장하지 않습니다.

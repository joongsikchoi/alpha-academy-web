"""퀀트 2인 메타 라벨링 학습·평가 (--task dennis | asness) (설계 4장·5장). 학과 서버에서 그대로 실행하는 단일 스크립트.

사용법:
    python train_meta.py --task dennis --data dennis_meta.parquet --out results/dennis [--label y|y_2x]
    python train_meta.py --task asness --data asness_meta.parquet --out results/asness

라벨
- 데니스: 규칙 조건 충족 1건의 거래비용(왕복 0.43%) 차감 순손익 > 0
- 애스니스: 월말 기준 종목의 다음 달 수익률 > 그 달 유니버스 중앙값 (00번 2-6장)

방식
- 확장창 워크포워드, 1년 단위: 학습 ~(T-2) / 검증 T-1 / 테스트 T
- purge: 다음 구간 시작일 이후에 끝나는 거래는 앞 구간에서 제거
- embargo: 학습 구간 끝과 검증 시작 사이 20거래일 공백
- 모델: 로지스틱 회귀(기준선) vs LightGBM(본 모델). 하이퍼파라미터는 검증 구간으로만 선택, 테스트는 회차당 1번
- 전략 비교: A = 규칙 전체, B = 규칙 + 필터(검증 구간에서 정한 점수 기준 이상만)
출력: metrics_by_fold.csv, strategy_ab.csv, feature_importance.csv, test_predictions.parquet, summary.json, lgbm_fold*.txt
주의: 점수는 보정 전이므로 '확률'이 아니라 '점수'라고 부른다. 사용자 화면에는 노출하지 않는다(관리자 전용).
"""
import argparse, glob, json, os, time
import numpy as np
import pandas as pd
import lightgbm as lgb
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, roc_auc_score, brier_score_loss, precision_score, recall_score

FEATURES = [
    "brk_strength", "n_ratio", "ret5", "ret20", "ret60", "ret120", "vol_ratio20", "pos_52w", "dist_52w_low",
    "log_tv20", "tv_rank_pct", "ma_gap50", "ma_gap200", "up_days20", "hist_vol60", "n_breakouts_60",
    "kospi_ret20", "kospi_ret60", "kospi_above_ma200", "kospi_vol20",
    "kosdaq_ret20", "kosdaq_ret60", "kosdaq_above_ma200", "kosdaq_vol20",
]
ASNESS_FEATURES = [
    "mom", "mom_pct", "ret1m", "ret3m", "ret6m", "vol60", "pos_52w", "log_tv60",
    "kospi_ret1m", "kospi_ret12m", "kospi_above_ma200", "kospi_vol60",
    "kosdaq_ret1m", "kosdaq_ret12m", "kosdaq_above_ma200", "kosdaq_vol60",
]
ASNESS_VALUE = ["PBR", "value_pct", "combo_pct", "log_mcap"]
EMBARGO = pd.offsets.BDay(20)
GRID = [dict(num_leaves=l, min_data_in_leaf=m, learning_rate=0.03, feature_fraction=0.8,
             bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0)
        for l in (15, 31) for m in (50, 200)]


def split(df, test_year):
    val_start = pd.Timestamp(f"{test_year - 1}-01-01")
    test_start = pd.Timestamp(f"{test_year}-01-01")
    test_end = pd.Timestamp(f"{test_year + 1}-01-01")
    tr = df[(df.exit_date < val_start - EMBARGO)]                       # purge + embargo
    va = df[(df.signal_date >= val_start) & (df.exit_date < test_start)]  # purge
    te = df[(df.signal_date >= test_start) & (df.signal_date < test_end)]
    return tr, va, te


def strat(sub):
    r = sub.net_ret
    wins, losses = r[r > 0], r[r <= 0]
    return dict(n=len(r), win_rate=(r > 0).mean() if len(r) else np.nan,
                avg_win=wins.mean(), avg_loss=losses.mean(),
                payoff=wins.mean() / -losses.mean() if len(losses) and len(wins) else np.nan,
                profit_factor=wins.sum() / -losses.sum() if len(losses) else np.nan,
                avg_net=r.mean(), sum_net=r.sum())


def strat_asness(sub, score):
    """월별 상위 3분위 동일가중 보유, 매달 왕복 비용 차감(보수적). 반환: 월평균·연환산 Sharpe·월 승률."""
    sub = sub.assign(_s=score)
    rets = []
    for ym, d in sub.groupby("ym"):
        top = d[d._s.rank(pct=True) > 2 / 3]
        rets.append(top.net_ret.mean() - d.fwd_ret.mean())  # 유니버스 평균 대비 초과
    r = pd.Series(rets)
    abs_r = [d[d._s.rank(pct=True) > 2 / 3].net_ret.mean() for _, d in sub.groupby("ym")]
    a = pd.Series(abs_r)
    return dict(n=int(len(sub)), months=len(r), avg_month_net=a.mean(), avg_month_excess=r.mean(),
                sharpe_excess=r.mean() / r.std() * np.sqrt(12) if r.std() > 0 else np.nan,
                hit_excess=(r > 0).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="dennis", choices=["dennis", "asness"])
    ap.add_argument("--data", default="dennis_meta.parquet")
    ap.add_argument("--out", default="results")
    ap.add_argument("--label", default="y")
    ap.add_argument("--first-test", type=int, default=2020)
    ap.add_argument("--threads", type=int, default=0, help="LightGBM CPU 스레드 수 (0=자동). 학과 서버에서는 4로 제한")
    ap.add_argument("--only-year", type=int, default=None, help="이 테스트 연도 1회차만 학습하고 저장 (느린 PC에서 나눠 실행)")
    ap.add_argument("--summarize", action="store_true", help="학습 없이 저장된 회차 결과만 모아 요약")
    ap.add_argument("--keep-frac", type=float, default=0.5, help="B 전략: 검증 구간 점수 상위 비율")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    df = pd.read_parquet(a.data)
    df["signal_date"] = pd.to_datetime(df.signal_date)
    df["exit_date"] = pd.to_datetime(df.exit_date)
    global FEATURES
    if a.task == "asness":
        # 가치(PBR)·시가총액은 전 기간의 90% 이상 채워져 있을 때만 특징으로 사용 (일부 기간만 있으면 국면 차이가 섞임)
        FEATURES = ASNESS_FEATURES + [c for c in ASNESS_VALUE if c in df.columns and df[c].notna().mean() >= 0.9]
    df = df.sort_values("signal_date").reset_index(drop=True)
    df[FEATURES] = df[FEATURES].replace([np.inf, -np.inf], np.nan)
    last_year = df.signal_date.dt.year.max()
    folds, ab, imps, preds = [], [], [], []
    t0 = time.time()
    years = [a.only_year] if a.only_year else ([] if a.summarize else range(a.first_test, last_year + 1))
    for T in years:
        tr, va, te = split(df, T)
        if len(te) < 50 or len(va) < 50:
            continue
        Xtr, ytr = tr[FEATURES], tr[a.label]
        Xva, yva = va[FEATURES], va[a.label]
        Xte, yte = te[FEATURES], te[a.label]
        # 기준선
        lr = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                           LogisticRegression(max_iter=2000, class_weight="balanced"))
        lr.fit(Xtr, ytr)
        p_lr = lr.predict_proba(Xte)[:, 1]
        # LightGBM: 검증 PR-AUC로 그리드 선택
        best = None
        pos_w = (1 - ytr.mean()) / ytr.mean()
        for params in GRID:
            p = dict(objective="binary", metric="average_precision", verbose=-1, seed=42, num_threads=a.threads,
                     scale_pos_weight=pos_w, **params)
            m = lgb.train(p, lgb.Dataset(Xtr, ytr), num_boost_round=2000,
                          valid_sets=[lgb.Dataset(Xva, yva)],
                          callbacks=[lgb.early_stopping(100, verbose=False)])
            s = average_precision_score(yva, m.predict(Xva, num_iteration=m.best_iteration))
            if best is None or s > best[0]:
                best = (s, m, params)
        _, gbm, params = best
        p_va = gbm.predict(Xva, num_iteration=gbm.best_iteration)
        p_te = gbm.predict(Xte, num_iteration=gbm.best_iteration)
        thr = float(np.quantile(p_va, 1 - a.keep_frac))
        gbm.save_model(os.path.join(a.out, f"lgbm_fold{T}.txt"), num_iteration=gbm.best_iteration)
        base = yte.mean()
        folds.append(dict(
            test_year=T, n_train=len(tr), n_val=len(va), n_test=len(te), pos_rate_test=base,
            prauc_lgbm=average_precision_score(yte, p_te), prauc_logit=average_precision_score(yte, p_lr),
            rocauc_lgbm=roc_auc_score(yte, p_te), rocauc_logit=roc_auc_score(yte, p_lr),
            brier_lgbm=brier_score_loss(yte, p_te), brier_logit=brier_score_loss(yte, p_lr),
            precision_lgbm=precision_score(yte, p_te >= thr, zero_division=0),
            recall_lgbm=recall_score(yte, p_te >= thr, zero_division=0),
            best_iter=gbm.best_iteration, **{f"hp_{k}": v for k, v in params.items() if k in ("num_leaves", "min_data_in_leaf")},
            threshold=thr))
        if a.task == "dennis":
            A = strat(te); A.update(test_year=T, strategy="A_rule")
            B = strat(te[p_te >= thr]); B.update(test_year=T, strategy="B_rule+filter")
        else:
            rule = te["combo_pct"] if "combo_pct" in FEATURES else te["mom_pct"]
            A = strat_asness(te, rule.values); A.update(test_year=T, strategy="A_rule_top_tertile")
            B = strat_asness(te, p_te); B.update(test_year=T, strategy="B_model_top_tertile")
        ab += [A, B]
        contrib = gbm.predict(Xte, num_iteration=gbm.best_iteration, pred_contrib=True)[:, :-1]
        imps.append(pd.DataFrame(dict(feature=FEATURES, test_year=T,
                                      gain=gbm.feature_importance("gain"),
                                      mean_abs_shap=np.abs(contrib).mean(0))))
        preds.append(te[["code", "signal_date", "exit_date", "net_ret", a.label] + (["ym", "fwd_ret"] if a.task == "asness" else [])].assign(
            score_lgbm=p_te, score_logit=p_lr, test_year=T, take_B=p_te >= thr))
        fd = os.path.join(a.out, "folds", str(T)); os.makedirs(fd, exist_ok=True)
        pd.DataFrame([folds[-1]]).to_csv(os.path.join(fd, "metrics.csv"), index=False)
        pd.DataFrame([A, B]).to_csv(os.path.join(fd, "ab.csv"), index=False)
        imps[-1].to_csv(os.path.join(fd, "imp.csv"), index=False)
        preds[-1].to_parquet(os.path.join(fd, "preds.parquet"), index=False)
        print(f"[{T}] test n={len(te)} pos={base:.3f} PR-AUC lgbm={folds[-1]['prauc_lgbm']:.3f} logit={folds[-1]['prauc_logit']:.3f}", flush=True)
    if a.only_year:
        return
    # 회차별 저장 파일에서 모아 요약 (한 번에 돌린 경우와 나눠 돌린 경우 모두 같은 경로)
    fdirs = sorted(glob.glob(os.path.join(a.out, "folds", "*")))
    folds = [r for d in fdirs for r in pd.read_csv(os.path.join(d, "metrics.csv")).to_dict("records")]
    ab = [r for d in fdirs for r in pd.read_csv(os.path.join(d, "ab.csv")).to_dict("records")]
    imps = [pd.read_csv(os.path.join(d, "imp.csv")) for d in fdirs]
    preds = [pd.read_parquet(os.path.join(d, "preds.parquet")) for d in fdirs]
    F = pd.DataFrame(folds); AB = pd.DataFrame(ab)
    I = pd.concat(imps).groupby("feature")[["gain", "mean_abs_shap"]].mean().sort_values("mean_abs_shap", ascending=False)
    P = pd.concat(preds)
    F.to_csv(os.path.join(a.out, "metrics_by_fold.csv"), index=False)
    AB.to_csv(os.path.join(a.out, "strategy_ab.csv"), index=False)
    I.to_csv(os.path.join(a.out, "feature_importance.csv"))
    P.to_parquet(os.path.join(a.out, "test_predictions.parquet"), index=False)
    # 보정 곡선 (10구간)
    P["bin"] = pd.qcut(P.score_lgbm, 10, labels=False, duplicates="drop")
    calib = P.groupby("bin").agg(score_mean=("score_lgbm", "mean"), pos_rate=(a.label, "mean"), n=(a.label, "size"))
    calib.to_csv(os.path.join(a.out, "calibration.csv"))
    if a.task == "dennis":
        allA, allB = strat(P), strat(P[P.take_B])
    else:
        P["ym"] = P.ym.astype(str)
        rule = P["combo_pct"] if "combo_pct" in P else None
        allA = AB[AB.strategy.str.startswith("A")].mean(numeric_only=True).to_dict()
        allB = AB[AB.strategy.str.startswith("B")].mean(numeric_only=True).to_dict()
    summary = dict(task=a.task, features=FEATURES, label=a.label, folds=len(F), seconds=round(time.time() - t0, 1),
                   prauc_lgbm_mean=F.prauc_lgbm.mean(), prauc_lgbm_std=F.prauc_lgbm.std(),
                   prauc_logit_mean=F.prauc_logit.mean(), pos_rate_mean=F.pos_rate_test.mean(),
                   lgbm_beats_logit_folds=int((F.prauc_lgbm > F.prauc_logit).sum()),
                   lgbm_beats_base_folds=int((F.prauc_lgbm > F.pos_rate_test).sum()),
                   A_all=allA, B_all=allB, top_features=I.head(8).index.tolist())
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), ensure_ascii=False, indent=2, default=float)
    print(json.dumps(summary, ensure_ascii=False, indent=2, default=float))


if __name__ == "__main__":
    main()

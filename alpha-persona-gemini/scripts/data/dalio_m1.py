"""달리오(Bridgewater) 13F 신규 편입 모델 실험 — protocol.md(사전 등록) 그대로 실행.

입력(읽기 전용):
  D4.parquet, cusip_cik_bf9b.parquet — origin/buffett/old-buffet-share 브랜치에서 `git show`로 캐시 폴더에 꺼냄(병합 없음)
  old_레이달리오_데이터.xlsx
출력: model/results/{summary.json, per_quarter.csv, paired.csv, coef_M.csv, describe_held_vs_not.csv}

사용: python scripts/data/dalio_m1.py
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from paths import F13_DIR, DOCS_DIR  # noqa: E402
from dalio_common import DATA, REPO, load_13f  # noqa: E402

BRANCH = "origin/buffett/old-buffet-share"
SRC = {"D4.parquet": "old_buffet_data/persona_ml/buffett/bf9b/work/D4.parquet",
       "cusip_cik_bf9b.parquet": "old_buffet_data/persona_ml/buffett/bf9b/data/cusip_cik_bf9b.parquet"}
CACHE = DATA / "_cache"
OUT = F13_DIR / "dalio_model_results"

SIZE = ["lflt_pit_sp", "lrev_pit_sp"]
FIN = ["roe_5y_sp", "roe_5y_sd_sp", "opm_5y_sp", "rev_cagr_5y_sp", "eq_assets_sp", "ey_flt_sp", "fcf_yield_flt_sp", "div_years5_sp"]
HIST = ["past8", "n_held8"]
MODELS = {"B1": SIZE, "B2": SIZE + ["SECTOR"], "M": SIZE + ["SECTOR"] + FIN, "B3": SIZE + ["SECTOR"] + HIST,
          "MH": SIZE + ["SECTOR"] + HIST + FIN, "MS": SIZE + ["SECTOR"] + FIN + ["sec_w"]}
C, N_BOOT, SEED = 0.5, 2000, 7


def fetch_branch_files() -> dict[str, Path]:
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    for name, path in SRC.items():
        f = CACHE / name
        if not f.exists():
            subprocess.run(["git", "fetch", "origin", BRANCH.split("/", 1)[1]], cwd=REPO, check=False, capture_output=True)
            blob = subprocess.run(["git", "show", f"{BRANCH}:{path}"], cwd=REPO, check=True, capture_output=True).stdout
            f.write_bytes(blob)
        out[name] = f
    return out


def build_panel() -> tuple[pd.DataFrame, dict]:
    files = fetch_branch_files()
    d4 = pd.read_parquet(files["D4.parquet"], columns=["cik", "t", "quarter", "sector", "lflt_pit"] + SIZE + FIN)
    cmap = pd.read_parquet(files["cusip_cik_bf9b.parquet"])[["CUSIP", "cik"]].dropna()
    d = load_13f()
    h = d["hold"]
    st = h[h.asset_class.str.startswith("개별주식")].merge(cmap, on="CUSIP", how="left")
    link = {"rows": float(st.cik.notna().mean()), "weight": float(st.loc[st.cik.notna(), "비중"].sum() / st["비중"].sum())}
    st = st.dropna(subset=["cik"])
    st["cik"] = st["cik"].astype(int)
    qn = sorted(st["분기"].unique())
    tq = {q: int(q[:4]) * 4 + int(q[-1]) - 1 for q in qn}
    held = {tq[q]: set(g.cik) for q, g in st.groupby("분기")}
    # Bridgewater 개별주식 안 업종 비중(분기 t 공시 기준) → 후보 업종에 붙임(MS 탐색용)
    sw = h[h.asset_class.str.startswith("개별주식")].groupby(["분기", "sector"])["비중"].sum()
    sw = (sw / sw.groupby(level=0).transform("sum")).rename("sec_w").reset_index()
    sw["sector"] = sw["sector"].replace("업종미확인", "미확인")
    sw["t"] = sw["분기"].map(lambda q: int(q[:4]) * 4 + int(q[-1]) - 1)

    d4 = d4[d4.t.isin(held) & (d4.t + 1).isin(held)].copy()
    d4["cik"] = d4["cik"].astype(int)
    d4["held_t"] = [c in held[t] for c, t in zip(d4.cik, d4.t)]
    d4["y"] = [c in held[t + 1] for c, t in zip(d4.cik, d4.t)]
    d4["n_held8"] = [sum(c in held.get(t - k, ()) for k in range(1, 9)) for c, t in zip(d4.cik, d4.t)]
    d4["past8"] = (d4.n_held8 > 0).astype(int)
    d4["sector"] = d4["sector"].fillna("미확인")
    d4 = d4.merge(sw[["t", "sector", "sec_w"]], on=["t", "sector"], how="left")
    d4["sec_w"] = d4["sec_w"].fillna(0.0)
    held_panel = d4.copy()
    cand = d4[~d4.held_t].copy()
    meta = {"link": link, "d4_rows_in_range": int(len(d4)), "candidates": int(len(cand)), "positives": int(cand.y.sum()),
            "held_rows_matched_in_D4": int(d4.held_t.sum()),
            "bw_stock_ciks_per_q_median": float(np.median([len(v) for v in held.values()]))}
    return cand, meta, held_panel


class Logit:
    def __init__(self, cols: list[str]):
        self.cols = cols

    def _x(self, df: pd.DataFrame, fit: bool) -> np.ndarray:
        num = [c for c in self.cols if c != "SECTOR"]
        X = df[num].astype(float).copy()
        if fit:
            self.med = X.median()
            self.miss = [c for c in num if X[c].isna().any()]
        for c in self.miss:
            X[c + "__missing"] = X[c].isna().astype(float)
        X = X.fillna(self.med)
        if "SECTOR" in self.cols:
            if fit:
                self.secs = sorted(df.sector.unique())[1:]
            for s in self.secs:
                X["sec_" + s] = (df.sector == s).astype(float)
        if fit:
            self.mu, self.sd = X.mean(), X.std().replace(0, 1)
            self.names = list(X.columns)
        X = X.reindex(columns=self.names, fill_value=0.0)
        return ((X - self.mu) / self.sd).to_numpy()

    def fit(self, df):
        self.m = LogisticRegression(C=C, class_weight="balanced", max_iter=2000).fit(self._x(df, True), df.y.astype(int))
        return self

    def predict(self, df):
        return self.m.decision_function(self._x(df, False))


def evaluate(cand: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    preds = []
    t_min = 2017 * 4
    for Y in range(2017, 2027):
        test = cand[(cand.t >= Y * 4) & (cand.t < Y * 4 + 4)]
        if test.empty:
            continue
        train = cand[cand.t + 1 <= Y * 4]
        p = test[["cik", "t", "quarter", "y", "past8"]].copy()
        p["B0"] = test["lflt_pit"].fillna(test["lflt_pit"].min() - 1).to_numpy()  # 결측은 최하위
        coefs = {}
        for name, cols in MODELS.items():
            mdl = Logit(cols).fit(train)
            p[name] = mdl.predict(test)
            if name == "M":
                coefs = dict(zip(mdl.names, mdl.m.coef_[0]))
        p["train_n"], p["train_pos"] = len(train), int(train.y.sum())
        preds.append(p)
        last_coef = coefs
    assert all(p.t.min() >= t_min for p in preds)
    return pd.concat(preds), last_coef


def per_quarter(P: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    rows = []
    for subset, mask in [("all", slice(None)), ("not_held_8q", P.past8 == 0)]:
        S = P.loc[mask]
        for q, g in S.groupby("quarter"):
            if g.y.sum() == 0 or g.y.all():
                continue
            r = {"subset": subset, "quarter": q, "n": len(g), "pos": int(g.y.sum()), "pos_rate": g.y.mean()}
            for m in names:
                s = g[m].to_numpy()
                r[f"{m}_auc"] = roc_auc_score(g.y, s)
                r[f"{m}_ap"] = average_precision_score(g.y, s)
                top = np.argsort(-s, kind="stable")[:100]
                r[f"{m}_rec100"] = g.y.to_numpy()[top].sum() / g.y.sum()
            rows.append(r)
    return pd.DataFrame(rows)


def boot_diff(pq: pd.DataFrame, a: str, b: str, metric: str) -> dict:
    rng = np.random.default_rng(SEED)
    d = (pq[f"{a}_{metric}"] - pq[f"{b}_{metric}"]).to_numpy()
    bs = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(N_BOOT)])
    return {"diff": float(d.mean()), "ci90": [float(np.quantile(bs, 0.05)), float(np.quantile(bs, 0.95))], "n_quarters": len(d)}


def describe_held(panel: pd.DataFrame) -> pd.DataFrame:
    """서술 통계: 같은 분기·업종·규모 5분위 안에서 Bridgewater 보유 − 미보유의 백분위 평균 차이."""
    x = panel[panel.t >= 2020 * 4].copy()  # 개별주식 위주로 바뀐 2020년 이후
    x["size_q"] = pd.qcut(x.lflt_pit_sp.rank(method="first"), 5, labels=False)
    out = []
    for f in FIN + ["lflt_pit_sp"]:
        g = x.dropna(subset=[f]).groupby(["t", "sector", "size_q", "held_t"])[f].mean().unstack("held_t").dropna()
        g.columns = ["not_held", "held"]
        cell_n = x.dropna(subset=[f]).groupby(["t", "sector", "size_q"]).held_t.sum().reindex(g.index)
        w = cell_n / cell_n.sum()
        diff = ((g.held - g.not_held) * w).sum()
        # 분기 블록 부트스트랩 90% 구간(같은 회사가 여러 분기 반복되므로 분기 단위로 묶음)
        dq = ((g.held - g.not_held) * cell_n).groupby(level="t").sum().to_numpy()
        nq = cell_n.groupby(level="t").sum().to_numpy()
        rng = np.random.default_rng(SEED)
        bs = []
        for _ in range(N_BOOT):
            i = rng.integers(0, len(dq), len(dq))
            bs.append(dq[i].sum() / nq[i].sum())
        out.append({"feature": f, "held_minus_not_pct_pts": round(float(diff), 4),
                    "ci90_lo": round(float(np.quantile(bs, 0.05)), 4), "ci90_hi": round(float(np.quantile(bs, 0.95)), 4),
                    "n_cells": int(len(g)), "n_quarters": int(len(dq)),
                    "n_held_rows": int(x.dropna(subset=[f]).held_t.sum()),
                    "n_held_companies": int(x.dropna(subset=[f]).loc[lambda z: z.held_t, "cik"].nunique())})
    return pd.DataFrame(out)


def main():
    OUT.mkdir(exist_ok=True)
    proto = (DOCS_DIR / "dalio_model_protocol.md").read_bytes()
    cand, meta, panel = build_panel()
    P, coef = evaluate(cand)
    names = ["B0"] + list(MODELS)
    pq = per_quarter(P, names)
    pq.to_csv(OUT / "per_quarter.csv", index=False, encoding="utf-8-sig", float_format="%.5f")
    pairs = []
    for subset in ["all", "not_held_8q"]:
        s = pq[pq.subset == subset]
        for a, b in [("M", "B2"), ("MH", "B3"), ("B2", "B0"), ("B1", "B0"), ("M", "B0"), ("B3", "B2"), ("MS", "M")]:
            for metric in ["auc", "ap", "rec100"]:
                pairs.append({"subset": subset, "a": a, "b": b, "metric": metric, **boot_diff(s, a, b, metric)})
    pr = pd.DataFrame(pairs)
    pr.to_csv(OUT / "paired.csv", index=False, encoding="utf-8-sig", float_format="%.5f")

    def passed(a, b, subsets):
        ok = True
        for s in subsets:
            for m in ["auc", "ap"]:
                r = pr[(pr.subset == s) & (pr.a == a) & (pr.b == b) & (pr.metric == m)].iloc[0]
                ok &= r.ci90[0] > 0
        return bool(ok)

    means = pq.groupby("subset")[[c for c in pq.columns if c.endswith(("_auc", "_ap", "_rec100"))] + ["pos_rate", "pos", "n"]].mean().round(4)
    pd.Series(coef).rename("coef").to_csv(OUT / "coef_M_last.csv", encoding="utf-8-sig", float_format="%.4f")
    desc = describe_held(panel)
    desc.to_csv(OUT / "describe_held_vs_not.csv", index=False, encoding="utf-8-sig")
    summ = {"protocol_sha256": hashlib.sha256(proto).hexdigest(), "meta": meta,
            "test_quarters": sorted(P.quarter.unique().tolist()),
            "mean_by_subset": means.to_dict(orient="index"),
            "decision": {"M_vs_B2_pass": passed("M", "B2", ["all", "not_held_8q"]), "MH_vs_B3_pass": passed("MH", "B3", ["all"])},
            "describe_held_vs_not_2020plus": desc.to_dict(orient="records")}
    (OUT / "summary.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    print(json.dumps(summ["meta"], ensure_ascii=False, indent=1))
    print(means.T.to_string())
    print(pr.assign(ci=pr.ci90.map(lambda c: f"[{c[0]:+.4f}, {c[1]:+.4f}]")).drop(columns="ci90").to_string())
    print(json.dumps(summ["decision"]))
    print(desc.to_string())


if __name__ == "__main__":
    main()

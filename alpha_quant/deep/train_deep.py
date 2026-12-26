"""딥러닝 비교 모델 (확장): LSTM · Transformer · MLP vs LightGBM. 학과 서버 GPU(0번)에서 실행.

같은 데이터·같은 라벨·같은 워크포워드(학습 ~T-2 / 검증 T-1 / 테스트 T, purge+embargo 20거래일)로
LightGBM 결과(lgbm_metrics/<task>.csv)와 나란히 비교한다. lightgbm 은 필요 없다(서버 미설치).

입력
- 표 특징: LightGBM 과 같은 특징 (중앙값 대치 + 표준화)
- 가격 시퀀스: 조건 충족일까지의 일봉 (데니스 60일, 애스니스 250일을 5일 단위로 묶은 50주)
  채널 = 종가 로그수익률, 고가/저가 로그폭, 시가→종가 로그수익률, 거래량 비율, KOSPI·KOSDAQ 로그수익률
모델
- mlp         : 표 특징만 (딥러닝 기준선)
- lstm        : 가격 시퀀스 LSTM + 표 특징
- transformer : 가격 시퀀스 Transformer 인코더 + 표 특징
선택: 검증 PR-AUC 로 조기 종료. 테스트는 회차당 1번. 점수는 보정 전이므로 '확률'로 부르지 않는다.

사용법:
  python3 train_deep.py --task dennis --out results_deep/dennis
  python3 train_deep.py --task asness --out results_deep/asness
  (--quick : 회차 2개·에폭 3으로 빠른 동작 확인)
"""
import argparse, json, os, time
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from sklearn.metrics import average_precision_score, roc_auc_score

DENNIS_FEATURES = [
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
EXTRA = ["log_mcap", "is_kospi", "sector_ret60", "capex_to_assets", "capex_growth", "asset_growth", "capex_to_ppe"]  # DART 특징(있으면 사용)
EMBARGO = pd.offsets.BDay(20)
SEQ = {"dennis": dict(L=60, stride=1), "asness": dict(L=50, stride=5)}


# ---------------- 워크포워드·전략 (train_meta.py 와 동일) ----------------
def split(df, test_year):
    val_start = pd.Timestamp(f"{test_year - 1}-01-01")
    test_start = pd.Timestamp(f"{test_year}-01-01")
    test_end = pd.Timestamp(f"{test_year + 1}-01-01")
    tr = df[(df.exit_date < val_start - EMBARGO)]
    va = df[(df.signal_date >= val_start) & (df.exit_date < test_start)]
    te = df[(df.signal_date >= test_start) & (df.signal_date < test_end)]
    return tr, va, te


def strat(sub):
    r = sub.net_ret
    wins, losses = r[r > 0], r[r <= 0]
    return dict(n=len(r), win_rate=(r > 0).mean() if len(r) else np.nan,
                payoff=wins.mean() / -losses.mean() if len(losses) and len(wins) else np.nan,
                profit_factor=wins.sum() / -losses.sum() if len(losses) else np.nan, avg_net=r.mean())


def strat_asness(sub, score):
    sub = sub.assign(_s=score)
    ex = [d[d._s.rank(pct=True) > 2 / 3].net_ret.mean() - d.fwd_ret.mean() for _, d in sub.groupby("ym")]
    r = pd.Series(ex)
    return dict(n=int(len(sub)), months=len(r), avg_month_excess=r.mean(),
                sharpe_excess=r.mean() / r.std() * np.sqrt(12) if r.std() > 0 else np.nan, hit_excess=(r > 0).mean())


# ---------------- 가격 시퀀스 ----------------
def build_sequences(df, px, idx, L, stride):
    """df 의 (code, signal_date) 마다 [채널 6, 길이 L] 시퀀스. 조건 충족일 장 마감까지의 정보만 사용."""
    ix = idx.pivot_table(index="date", columns="index", values="close").sort_index()
    ix_lr = np.log(ix).diff()
    out = np.zeros((len(df), L, 6), dtype=np.float32)
    ok = np.zeros(len(df), dtype=bool)
    need = L * stride + 1
    pos_in_df = {c: g.index.values for c, g in df.groupby("code")}
    for code, g in px[px.code.isin(pos_in_df)].groupby("code"):
        g = g.sort_values("date")
        d = g.date.values
        o, h, l, c, v = (g[k].to_numpy(float) for k in ("open", "high", "low", "close", "volume"))
        bad = (o <= 0) | (h <= 0) | (l <= 0)
        o, h, l = np.where(bad, c, o), np.where(bad, c, h), np.where(bad, c, l)
        kospi = ix_lr["KOSPI"].reindex(d).to_numpy(float)
        kosdaq = ix_lr["KOSDAQ"].reindex(d).to_numpy(float)
        rows = pos_in_df[code]
        ends = np.searchsorted(d, df.loc[rows, "signal_date"].values, side="right") - 1
        for r, e in zip(rows, ends):
            if e < need - 1 or c[e] <= 0:
                continue
            sl = slice(e - need + 1, e + 1)
            cc, hh, ll, oo, vv = c[sl], h[sl], l[sl], o[sl], v[sl]
            kp, kd = kospi[sl], kosdaq[sl]
            if stride == 1:
                lr = np.log(cc[1:] / cc[:-1])
                hl = np.log(hh[1:] / ll[1:])
                oc = np.log(cc[1:] / oo[1:])
                vr = np.log1p(vv[1:]) - np.log1p(vv[1:].mean())
                a, b = kp[1:], kd[1:]
            else:
                cs = cc[::stride]
                lr = np.log(cs[1:] / cs[:-1])
                hb = hh[1:].reshape(L, stride).max(1); lb = ll[1:].reshape(L, stride).min(1)
                hl = np.log(hb / lb)
                ob = oo[1:].reshape(L, stride)[:, 0]
                oc = np.log(cs[1:] / ob)
                vb = np.log1p(vv[1:]).reshape(L, stride).mean(1)
                vr = vb - vb.mean()
                a = np.nansum(kp[1:].reshape(L, stride), 1); b = np.nansum(kd[1:].reshape(L, stride), 1)
            seq = np.stack([lr, hl, oc, vr, a, b], 1)
            seq = np.nan_to_num(seq, nan=0.0, posinf=0.0, neginf=0.0)
            out[r] = np.clip(seq, -1.0, 1.0) if stride == 1 else np.clip(seq, -2.0, 2.0)
            ok[r] = True
    return out, ok


# ---------------- 모델 ----------------
class MLP(nn.Module):
    def __init__(self, n_static, h=64, **_):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(n_static, h), nn.ReLU(), nn.Dropout(0.2), nn.Linear(h, h), nn.ReLU(), nn.Dropout(0.2), nn.Linear(h, 1))

    def forward(self, seq, st):
        return self.net(st).squeeze(-1)


class LSTMNet(nn.Module):
    def __init__(self, n_static, n_ch=6, h=64, **_):
        super().__init__()
        self.lstm = nn.LSTM(n_ch, h, batch_first=True)
        self.st = nn.Sequential(nn.Linear(n_static, h), nn.ReLU())
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(2 * h, h), nn.ReLU(), nn.Linear(h, 1))

    def forward(self, seq, st):
        _, (hn, _) = self.lstm(seq)
        return self.head(torch.cat([hn[-1], self.st(st)], 1)).squeeze(-1)


class TransformerNet(nn.Module):
    def __init__(self, n_static, n_ch=6, h=64, L=60, **_):
        super().__init__()
        self.proj = nn.Linear(n_ch, h)
        self.pos = nn.Parameter(torch.zeros(1, L, h))
        layer = nn.TransformerEncoderLayer(h, 4, dim_feedforward=2 * h, dropout=0.1, batch_first=True)
        self.enc = nn.TransformerEncoder(layer, 2)
        self.st = nn.Sequential(nn.Linear(n_static, h), nn.ReLU())
        self.head = nn.Sequential(nn.Dropout(0.2), nn.Linear(2 * h, h), nn.ReLU(), nn.Linear(h, 1))

    def forward(self, seq, st):
        z = self.enc(self.proj(seq) + self.pos)
        return self.head(torch.cat([z.mean(1), self.st(st)], 1)).squeeze(-1)


MODELS = {"mlp": MLP, "lstm": LSTMNet, "transformer": TransformerNet}


def predict(model, S, X, dev, bs=4096):
    model.eval(); out = []
    with torch.no_grad():
        for i in range(0, len(X), bs):
            out.append(torch.sigmoid(model(S[i:i + bs].to(dev), X[i:i + bs].to(dev))).cpu().numpy())
    return np.concatenate(out) if out else np.array([])


def fit(name, Str, Xtr, ytr, Sva, Xva, yva, L, dev, epochs, seed=42):
    torch.manual_seed(seed); np.random.seed(seed)
    model = MODELS[name](n_static=Xtr.shape[1], L=L).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    pw = torch.tensor((1 - ytr.mean()) / ytr.mean(), dtype=torch.float32, device=dev)
    lossf = nn.BCEWithLogitsLoss(pos_weight=pw)
    yt = torch.tensor(ytr, dtype=torch.float32)
    best, best_state, bad = -1, None, 0
    n = len(Xtr)
    for ep in range(epochs):
        model.train()
        perm = torch.randperm(n)
        for i in range(0, n, 512):
            b = perm[i:i + 512]
            opt.zero_grad()
            loss = lossf(model(Str[b].to(dev), Xtr[b].to(dev)), yt[b].to(dev))
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
        s = average_precision_score(yva, predict(model, Sva, Xva, dev))
        if s > best:
            best, bad = s, 0
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= 4:
                break
    model.load_state_dict(best_state)
    return model, best, ep + 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="dennis", choices=["dennis", "asness"])
    ap.add_argument("--data", default=None)
    ap.add_argument("--prices", default="prices.parquet")
    ap.add_argument("--index", default="index.parquet")
    ap.add_argument("--out", default=None)
    ap.add_argument("--label", default="y")
    ap.add_argument("--first-test", type=int, default=2020)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--models", default="mlp,lstm,transformer")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    torch.set_num_threads(a.threads)
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    data = a.data or f"{a.task}_meta.parquet"
    out = a.out or os.path.join("results_deep", a.task)
    os.makedirs(out, exist_ok=True)
    print("장치:", dev, torch.cuda.get_device_name(0) if dev.type == "cuda" else "", flush=True)

    df = pd.read_parquet(data)
    df["signal_date"] = pd.to_datetime(df.signal_date); df["exit_date"] = pd.to_datetime(df.exit_date)
    df = df.sort_values("signal_date").reset_index(drop=True)
    if a.task == "dennis":
        feats = DENNIS_FEATURES + [c for c in EXTRA if c in df.columns and df[c].notna().mean() >= 0.5]
    else:
        feats = ASNESS_FEATURES + [c for c in ASNESS_VALUE if c in df.columns and df[c].notna().mean() >= 0.9]
        feats += [c for c in EXTRA if c in df.columns and c not in feats and df[c].notna().mean() >= 0.5]
    df[feats] = df[feats].replace([np.inf, -np.inf], np.nan)
    t0 = time.time()
    cache = os.path.join(out, "seq_cache.npz")
    if os.path.exists(cache):
        z = np.load(cache); seqs, ok = z["seqs"], z["ok"]
    else:
        px = pd.read_parquet(a.prices); px["date"] = pd.to_datetime(px.date)
        idx = pd.read_parquet(a.index); idx["date"] = pd.to_datetime(idx.date)
        seqs, ok = build_sequences(df, px, idx, **SEQ[a.task])
        np.savez_compressed(cache, seqs=seqs, ok=ok)
    print(f"시퀀스 준비 {time.time() - t0:.0f}초, 사용 가능 {ok.mean():.1%}", flush=True)
    df = df[ok].reset_index(drop=True); seqs = seqs[ok]
    L = SEQ[a.task]["L"]
    names = a.models.split(",")
    years = list(range(a.first_test, df.signal_date.dt.year.max() + 1))
    if a.quick:
        years, a.epochs = years[-2:], 3
    rows, ab, preds = [], [], []
    for T in years:
        tr, va, te = split(df, T)
        if len(te) < 50 or len(va) < 50:
            continue
        med = tr[feats].median()
        mu = tr[feats].fillna(med).mean(); sd = tr[feats].fillna(med).std().replace(0, 1)
        prep = lambda d: torch.tensor(((d[feats].fillna(med) - mu) / sd).clip(-5, 5).to_numpy(np.float32))
        sstd = seqs[tr.index].reshape(-1, 6).std(0) + 1e-6
        sq = lambda d: torch.tensor(seqs[d.index] / sstd)
        Xtr, Xva, Xte = prep(tr), prep(va), prep(te)
        Str, Sva, Ste = sq(tr), sq(va), sq(te)
        ytr, yva, yte = tr[a.label].to_numpy(), va[a.label].to_numpy(), te[a.label].to_numpy()
        row = dict(test_year=T, n_train=len(tr), n_val=len(va), n_test=len(te), pos_rate_test=yte.mean())
        P = te[["code", "signal_date", "net_ret", a.label] + (["ym", "fwd_ret"] if a.task == "asness" else [])].copy()
        for nm in names:
            t1 = time.time()
            model, vbest, eps = fit(nm, Str, Xtr, ytr, Sva, Xva, yva, L, dev, a.epochs)
            p_va, p_te = predict(model, Sva, Xva, dev), predict(model, Ste, Xte, dev)
            thr = float(np.quantile(p_va, 0.5))
            row.update({f"prauc_{nm}": average_precision_score(yte, p_te), f"rocauc_{nm}": roc_auc_score(yte, p_te),
                        f"val_prauc_{nm}": vbest, f"epochs_{nm}": eps, f"sec_{nm}": round(time.time() - t1, 1)})
            P[f"score_{nm}"] = p_te
            if a.task == "dennis":
                B = strat(te[p_te >= thr])
            else:
                B = strat_asness(te, p_te)
            B.update(test_year=T, strategy=f"B_{nm}"); ab.append(B)
            torch.save(model.state_dict(), os.path.join(out, f"{nm}_fold{T}.pt"))
            print(f"[{T}] {nm:11s} PR-AUC test={row[f'prauc_{nm}']:.3f} val={vbest:.3f} epochs={eps} {row[f'sec_{nm}']}s", flush=True)
        A = strat(te) if a.task == "dennis" else strat_asness(te, (te["combo_pct"] if "combo_pct" in te else te["mom_pct"]).values)
        A.update(test_year=T, strategy="A_rule"); ab.append(A)
        rows.append(row); preds.append(P.assign(test_year=T))
        pd.DataFrame(rows).to_csv(os.path.join(out, "metrics_by_fold.csv"), index=False)
    F = pd.DataFrame(rows)
    pd.DataFrame(ab).to_csv(os.path.join(out, "strategy_ab.csv"), index=False)
    pd.concat(preds).to_parquet(os.path.join(out, "test_predictions.parquet"), index=False)
    summ = dict(task=a.task, device=str(dev), features=feats, seq=SEQ[a.task], folds=len(F), minutes=round((time.time() - t0) / 60, 1),
                pos_rate_mean=float(F.pos_rate_test.mean()),
                **{f"prauc_{nm}_mean": float(F[f"prauc_{nm}"].mean()) for nm in names})
    # LightGBM 결과가 같이 있으면 나란히 비교
    lg = os.path.join("lgbm_metrics", f"{a.task}.csv")
    if os.path.exists(lg):
        G = pd.read_csv(lg)[["test_year", "prauc_lgbm", "prauc_logit"]]
        C = F[["test_year", "pos_rate_test"] + [f"prauc_{nm}" for nm in names]].merge(G, on="test_year", how="left")
        C.to_csv(os.path.join(out, "compare_with_lgbm.csv"), index=False)
        summ["prauc_lgbm_mean_same_folds"] = float(C.prauc_lgbm.mean())
        summ["prauc_logit_mean_same_folds"] = float(C.prauc_logit.mean())
    json.dump(summ, open(os.path.join(out, "summary.json"), "w"), ensure_ascii=False, indent=2, default=float)
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()

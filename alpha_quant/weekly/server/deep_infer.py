"""데니스 딥러닝 앙상블 추론 (학과 서버 주간 배치용, CPU로 충분).
models/dennis_deep/ 의 MLP·LSTM(시드 3개) 6개 점수 평균 = score_deep. 기준(threshold) 이상이면 filter_pass.
모델 구조·시퀀스 만드는 방식은 deep/train_deep.py 와 같다(이 파일에 복사해 둠, 바꿀 때 같이 바꿀 것).
점수는 보정 전 값이라 '확률'로 부르지 않는다. 관리자 화면 전용.
"""
import os, json
import numpy as np
import pandas as pd
import torch
import torch.nn as nn

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "models", "dennis_deep")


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


MODELS = {"mlp": MLP, "lstm": LSTMNet}


class DennisDeep:
    def __init__(self, d=DIR):
        torch.set_num_threads(int(os.environ.get("QUANT_WORKERS", "4")))
        self.info = json.load(open(os.path.join(d, "norm.json"), encoding="utf-8"))
        self.feats = self.info["features"]
        self.med = pd.Series(self.info["median"])[self.feats]
        self.mu = pd.Series(self.info["mean"])[self.feats]
        self.sd = pd.Series(self.info["std"])[self.feats]
        self.sstd = np.array(self.info["seq_std"], dtype=np.float32)
        self.threshold = self.info["threshold"]
        self.nets = []
        for s in self.info["seeds"]:
            for nm in self.info["models"]:
                m = MODELS[nm](n_static=len(self.feats), L=self.info["seq_len"])
                m.load_state_dict(torch.load(os.path.join(d, f"{nm}_s{s}.pt"), map_location="cpu"))
                m.eval(); self.nets.append(m)

    def score(self, sig, px, idx, date_col="date"):
        """sig: code, date_col, 특징 열. 돌려주는 값: 점수 배열(시퀀스를 못 만든 종목은 NaN)."""
        d = sig[["code", date_col]].rename(columns={date_col: "signal_date"}).reset_index(drop=True)
        d["signal_date"] = pd.to_datetime(d.signal_date)
        seqs, ok = build_sequences(d, px, idx, L=self.info["seq_len"], stride=self.info["seq_stride"])
        X = sig[self.feats].astype(float).replace([np.inf, -np.inf], np.nan).reset_index(drop=True)
        X = ((X.fillna(self.med) - self.mu) / self.sd).clip(-5, 5).to_numpy(np.float32)
        S, Xt = torch.tensor(seqs / self.sstd), torch.tensor(X)
        with torch.no_grad():
            p = np.mean([torch.sigmoid(m(S, Xt)).numpy() for m in self.nets], 0)
        p[~ok] = np.nan
        return p

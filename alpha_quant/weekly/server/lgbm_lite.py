"""LightGBM 모델 파일(.txt)을 lightgbm 없이 numpy만으로 읽어 예측한다.

학과 서버(GPU 서버)에는 lightgbm이 없어서(2026-11-25 확인) 주간 배치 추론용으로 만든 것.
지원 범위: 이진 분류(objective=binary), 수치형 특징만(범주형 분할 없음). 학습 코드가 이 조건으로 만든다.
lightgbm.Booster.predict 와 같은 값이 나오는지 tests/test_lgbm_lite.py 로 확인한다.
"""
import math
import numpy as np

_ZERO = 1e-35  # lightgbm kZeroThreshold


class Tree:
    def __init__(self, kv):
        self.num_leaves = int(kv["num_leaves"])
        self.leaf_value = np.array(kv["leaf_value"].split(), dtype=float)
        if self.num_leaves > 1:
            if int(kv.get("num_cat", "0")) > 0:
                raise ValueError("범주형 분할은 지원하지 않음")
            self.feat = np.array(kv["split_feature"].split(), dtype=int)
            self.thr = np.array(kv["threshold"].split(), dtype=float)
            dt = np.array(kv["decision_type"].split(), dtype=int)
            self.default_left = (dt & 2) > 0
            self.missing = (dt >> 2) & 3  # 0 None, 1 Zero, 2 NaN
            self.left = np.array(kv["left_child"].split(), dtype=int)
            self.right = np.array(kv["right_child"].split(), dtype=int)

    def predict(self, X):
        n = X.shape[0]
        if self.num_leaves == 1:
            return np.full(n, self.leaf_value[0])
        node = np.zeros(n, dtype=int)
        active = np.ones(n, dtype=bool)
        out = np.empty(n)
        while active.any():
            idx = np.nonzero(active)[0]
            nd = node[idx]
            f = self.feat[nd]
            x = X[idx, f]
            mt = self.missing[nd]
            isnan = np.isnan(x)
            x = np.where(isnan & (mt != 2), 0.0, x)
            use_default = ((mt == 1) & (np.abs(x) <= _ZERO)) | ((mt == 2) & isnan)
            go_left = np.where(use_default, self.default_left[nd], x <= self.thr[nd])
            nxt = np.where(go_left, self.left[nd], self.right[nd])
            leaf = nxt < 0
            out[idx[leaf]] = self.leaf_value[~nxt[leaf]]
            active[idx[leaf]] = False
            node[idx[~leaf]] = nxt[~leaf]
        return out


class LiteBooster:
    def __init__(self, path):
        text = open(path, encoding="utf-8").read()
        header, _, rest = text.partition("\nTree=")
        h = dict(l.split("=", 1) for l in header.splitlines() if "=" in l)
        if not h.get("objective", "").startswith("binary"):
            raise ValueError("이진 분류 모델만 지원")
        self.sigmoid = float(h["objective"].split("sigmoid:")[1]) if "sigmoid:" in h["objective"] else 1.0
        self.feature_names = h["feature_names"].split()
        self.trees = []
        for block in ("Tree=" + rest).split("\nTree=")[0:]:
            block = block.split("end of trees")[0]
            kv = dict(l.split("=", 1) for l in block.splitlines() if "=" in l and not l.startswith("Tree="))
            if "leaf_value" in kv:
                self.trees.append(Tree(kv))

    def raw_score(self, X):
        X = np.asarray(X, dtype=float)
        s = np.zeros(X.shape[0])
        for t in self.trees:
            s += t.predict(X)
        return s

    def predict(self, X):
        """lightgbm 의 predict 와 같은 점수(0~1). 보정 전이므로 '확률'로 표기하지 않는다."""
        return 1.0 / (1.0 + np.exp(-self.sigmoid * self.raw_score(X)))

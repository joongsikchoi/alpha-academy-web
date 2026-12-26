"""handoff 저장소. 운영은 S3(EC2 인스턴스 역할), 테스트·로컬은 폴더."""
import os
from pathlib import Path

from ..config import AWS_REGION, S3_BUCKET

PREFIXES = ("handoff/weekly/", "handoff/daily/")
ALLOWED_FILES = {"dennis_signals_user.csv", "dennis_signals_admin.csv", "asness_scores_user.csv",
                 "asness_scores_admin.csv", "summary.json", "dennis_backtest.json", "asness_backtest.json",
                 "dennis_yearly.csv", "asness_yearly.csv", "llm_weekly.json", "debate_api.json", "briefing.json", "manifest.json",
                 "_SUCCESS"}


class LocalSource:
    def __init__(self, root: str):
        self.root = Path(root)

    def batches(self):
        out = []
        for p in PREFIXES:
            d = self.root / p
            if d.exists():
                out += [f"{p}{x.name}" for x in d.iterdir() if (x / "_SUCCESS").exists()]
        return out

    def files(self, key):
        return [x.name for x in (self.root / key).iterdir()]

    def read(self, key, name):
        return (self.root / key / name).read_bytes()


class S3Source:
    def __init__(self, bucket: str = S3_BUCKET):
        import boto3
        self.s3, self.bucket = boto3.client("s3", region_name=AWS_REGION), bucket

    def _keys(self, prefix):
        pag = self.s3.get_paginator("list_objects_v2")
        for page in pag.paginate(Bucket=self.bucket, Prefix=prefix):
            for o in page.get("Contents", []):
                yield o["Key"]

    def batches(self):
        return sorted({k.rsplit("/", 1)[0] for p in PREFIXES for k in self._keys(p) if k.endswith("/_SUCCESS")})

    def files(self, key):
        return [k.rsplit("/", 1)[1] for k in self._keys(key + "/")]

    def read(self, key, name):
        return self.s3.get_object(Bucket=self.bucket, Key=f"{key}/{name}")["Body"].read()


def presign_put(key: str, expires: int = 900) -> str:
    import boto3
    s3 = boto3.client("s3", region_name=AWS_REGION)
    return s3.generate_presigned_url("put_object", Params={"Bucket": S3_BUCKET, "Key": key}, ExpiresIn=expires)


def source_from_env():
    root = os.environ.get("HANDOFF_LOCAL_DIR")
    return LocalSource(root) if root else S3Source()

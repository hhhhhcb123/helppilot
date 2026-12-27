# -*- coding: utf-8 -*-
"""HelpPilot 配置：路径 + .env 读取。"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
POLICY_DIR = DATA_DIR / "policies"
DB_PATH = DATA_DIR / "helppilot.db"
CHECKPOINT_PATH = DATA_DIR / "checkpoints.db"
CHROMA_DIR = DATA_DIR / "chroma"

# embedding 模型缓存：
# - 本地：优先项目内 fastembed_cache；没有就用隔壁 campus-qa 已下载的那份
# - 云端（Streamlit Cloud）：没有现成缓存 → 用项目内 fastembed_cache，首次运行自动下载（约 90MB）
_local_cache = ROOT / "fastembed_cache"
_sibling_cache = ROOT.parent / "campus-qa" / "fastembed_cache"
if _local_cache.exists():
    FASTEMBED_CACHE = _local_cache
elif _sibling_cache.exists():
    FASTEMBED_CACHE = _sibling_cache
else:
    FASTEMBED_CACHE = _local_cache
EMBED_MODEL = "BAAI/bge-small-zh-v1.5"


def _load_dotenv() -> None:
    p = ROOT / ".env"
    if not p.exists():
        return
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

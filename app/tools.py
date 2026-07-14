from __future__ import annotations

import csv
import hashlib
import html
import json
import math
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests
from .config import settings
from .modes import ModeSpec, get_mode_spec
from .semantic_retrieval import semantic_rank_documents


REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
OUTPUTS_DIR = REPO_ROOT / "outputs"
PROBE_SCRIPT = SCRIPTS_DIR / "meta_multidb_probe.py"
CACHE_DIR = OUTPUTS_DIR / "_cache"
ABSTRACT_CACHE_PATH = CACHE_DIR / "abstract_cache.json"
LLM_TRIAGE_CACHE_PATH = CACHE_DIR / "llm_triage_cache.json"
EXPANSION_CACHE_PATH = CACHE_DIR / "expansion_cache.json"
EXPANSION_LOOKUP_CACHE_PATH = CACHE_DIR / "expansion_lookup_cache.json"
_CACHE_LOCK = threading.Lock()
_JOURNAL_PRIOR_LOCK = threading.Lock()
_JOURNAL_PRIOR_CACHE: Dict[str, Any] = {"loaded": False, "path": "", "by_title": {}, "by_issn": {}}

MESH_LOOKUP_URL = "https://id.nlm.nih.gov/mesh/lookup/term"
UMLS_SEARCH_URL = "https://uts-ws.nlm.nih.gov/rest/search/current"
EXPANSION_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "into",
    "using",
    "use",
    "study",
    "effect",
    "effects",
    "trial",
    "randomized",
    "randomised",
    "controlled",
    "mental",
    "health",
    "anxiety",
    "depression",
    "counseling",
    "counselling",
    "chatbot",
    "ai",
    "llm",
    "chatgpt",
}

DEFAULT_AI_SIGNAL_REGEX_PATTERNS: Tuple[str, ...] = (
    r"\b(ai|a\.i\.)\b",
    r"\bartificial intelligence\b",
    r"\bchatbot(s)?\b",
    r"\bconversational ai\b",
    r"\bconversational agent(s)?\b",
    r"\bvirtual agent(s)?\b",
    r"\bembodied conversational agent(s)?\b",
    r"\bintelligent agent(s)?\b",
    r"\bllm(s)?\b",
    r"\blarge language model(s)?\b",
    r"\blanguage model(s)?\b",
    r"\bfoundation model(s)?\b",
    r"\bgpt[- ]?\d*\b",
    r"\bchatgpt\b",
    r"\bcopilot\b",
    r"\bclaude\b",
    r"\bgemini\b",
    r"\bllama\b",
    r"\bmistral\b",
    r"\bqwen\b",
    r"\bwenxin\b",
    r"\bernie\b",
    r"\bpalm\b",
    r"\bretrieval[- ]augmented generation\b",
    r"\brag\b",
    r"\bagentic\b",
    r"\bgenerative ai\b",
    r"\bgenai\b",
    r"\bmachine learning\b",
    r"\bdeep learning\b",
    r"\bneural network(s)?\b",
    r"\btransformer(s)?\b",
    r"生成式人工智能",
    r"生成式AI",
    r"大语言模型",
    r"语言模型",
    r"基础模型",
    r"智能体",
    r"对话智能体",
    r"聊天机器人",
    r"机器学习",
    r"深度学习",
    r"神经网络",
    r"检索增强生成",
)

DEFAULT_AI_GROUP_MARKER_HINTS: Tuple[str, ...] = (
    "ai",
    "a.i.",
    "artificial intelligence",
    "chatbot",
    "conversational ai",
    "conversational agent",
    "virtual agent",
    "embodied conversational agent",
    "intelligent agent",
    "llm",
    "large language model",
    "language model",
    "foundation model",
    "generative ai",
    "genai",
    "machine learning",
    "deep learning",
    "neural network",
    "transformer",
    "retrieval augmented generation",
    "rag",
    "agentic",
    "gpt",
    "chatgpt",
    "copilot",
    "claude",
    "gemini",
    "llama",
    "mistral",
    "qwen",
    "wenxin",
    "ernie",
    "palm",
    "生成式人工智能",
    "生成式ai",
    "大语言模型",
    "语言模型",
    "基础模型",
    "智能体",
    "对话智能体",
    "聊天机器人",
    "机器学习",
    "深度学习",
    "神经网络",
    "检索增强生成",
)

AI_SIGNAL_PATTERNS: List[re.Pattern[str]] = [re.compile(p, re.I) for p in DEFAULT_AI_SIGNAL_REGEX_PATTERNS]
AI_GROUP_MARKER_HINTS: Tuple[str, ...] = DEFAULT_AI_GROUP_MARKER_HINTS
_AI_SIGNAL_LEXICON_LOCK = threading.Lock()
_AI_SIGNAL_LEXICON_CACHE: Dict[str, Any] = {
    "loaded": False,
    "path": "",
    "mtime": None,
    "patterns": AI_SIGNAL_PATTERNS,
    "group_marker_hints": list(AI_GROUP_MARKER_HINTS),
}

DEFAULT_TITLE_TRIAGE_REVIEW_PATTERNS: Tuple[str, ...] = (
    r"\bmeta[- ]analys\w*\b",
    r"\bnetwork meta[- ]analys\w*\b",
    r"\bsystematic review\b",
    r"\bscoping review\b",
    r"\brapid review\b",
    r"\bumbrella review\b",
    r"\bnarrative review\b",
    r"\breview\b",
    r"\bstudy protocol\b",
    r"\bprotocol\b",
    r"\bregistered\b",
    r"\bprisma\b",
    r"系统综述",
    r"综述",
    r"荟萃分析",
    r"meta分析",
    r"Meta分析",
    r"研究方案",
    r"方案研究",
    r"预注册",
    r"注册",
)

DEFAULT_TITLE_TRIAGE_INTERVENTION_DESIGN_PATTERNS: Tuple[str, ...] = (
    r"\brandomi[sz]ed\b",
    r"\brandomi[sz]ation\b",
    r"\brct\b",
    r"\btrial\b",
    r"\bcontrolled\b",
    r"\bcluster[- ]randomi[sz]ed\b",
    r"\bquasi[- ]experimental\b",
    r"\bpragmatic trial\b",
    r"\bclinical trial\b",
    r"随机对照",
    r"随机试验",
    r"随机分组",
    r"集群随机",
    r"准实验",
    r"对照试验",
    r"临床试验",
)

DEFAULT_TITLE_TRIAGE_INTERVENTION_ACTION_PATTERNS: Tuple[str, ...] = (
    r"\bintervention\b",
    r"\btreatment\b",
    r"\btherapy\b",
    r"\bprogram(me)?\b",
    r"\btraining\b",
    r"\bprevent\w+\b",
    r"\befficacy\b",
    r"\beffectiveness\b",
    r"\bimplementation\b",
    r"干预",
    r"治疗",
    r"疗法",
    r"项目",
    r"训练",
    r"预防",
    r"有效性",
    r"效果",
    r"实施",
)

DEFAULT_TITLE_TRIAGE_OBSERVATIONAL_PATTERNS: Tuple[str, ...] = (
    r"\bcross[- ]sectional\b",
    r"\bcohort\b",
    r"\bcase[- ]control\b",
    r"\blongitudinal\b",
    r"\bobservational\b",
    r"\bassociation\b",
    r"\bcorrelat\w*\b",
    r"\bmediat\w*\b",
    r"\bpredict\w*\b",
    r"\brisk factor\b",
    r"\bincidence\b",
    r"\bprevalence\b",
    r"\bsurvey\b",
    r"\bqualitative\b",
    r"\bmixed methods?\b",
    r"\beditorial\b",
    r"\bcommentary\b",
    r"\bletter( to the editor)?\b",
    r"\bscoping\b",
    r"横断面",
    r"队列",
    r"病例对照",
    r"观察性",
    r"相关性",
    r"相关研究",
    r"中介",
    r"预测",
    r"风险因素",
    r"患病率",
    r"发病率",
    r"问卷",
    r"质性",
    r"混合方法",
    r"社论",
    r"评论",
    r"来信",
)

_TITLE_TRIAGE_LEXICON_LOCK = threading.Lock()
_TITLE_TRIAGE_LEXICON_CACHE: Dict[str, Any] = {
    "loaded": False,
    "path": "",
    "mtime": None,
    "review_patterns": [re.compile(p, re.I) for p in DEFAULT_TITLE_TRIAGE_REVIEW_PATTERNS],
    "intervention_design_patterns": [re.compile(p, re.I) for p in DEFAULT_TITLE_TRIAGE_INTERVENTION_DESIGN_PATTERNS],
    "intervention_action_patterns": [re.compile(p, re.I) for p in DEFAULT_TITLE_TRIAGE_INTERVENTION_ACTION_PATTERNS],
    "observational_patterns": [re.compile(p, re.I) for p in DEFAULT_TITLE_TRIAGE_OBSERVATIONAL_PATTERNS],
}

BUILTIN_GROUP_EXPANSIONS: List[Tuple[List[str], List[str]]] = [
    (
        [
            "中学生",
            "初中生",
            "青少年",
            "adolescent",
            "adolescence",
            "middle school",
            "junior high school",
            "secondary school",
            "teenager",
        ],
        [
            "adolescent",
            "adolescence",
            "middle school",
            "junior high school",
            "secondary school",
            "teenager",
            "youth",
        ],
    ),
    (
        [
            "小学生",
            "小学",
            "儿童",
            "children",
            "child",
            "primary school",
            "elementary school",
            "pupil",
        ],
        ["children", "child", "primary school", "elementary school", "pupil"],
    ),
    (
        ["高中生", "high school", "senior high school", "secondary school student"],
        ["high school", "senior high school", "secondary school"],
    ),
]


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    return text or "topic"


def _norm_title(text: str) -> str:
    t = (text or "").lower()
    t = re.sub(r"[^a-z0-9]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _load_ai_signal_lexicon() -> Dict[str, Any]:
    lexicon_path = (REPO_ROOT / settings.ai_signal_lexicon_path).resolve()
    key_path = str(lexicon_path)
    mtime = lexicon_path.stat().st_mtime if lexicon_path.exists() else -1.0
    with _AI_SIGNAL_LEXICON_LOCK:
        if (
            _AI_SIGNAL_LEXICON_CACHE.get("loaded")
            and _AI_SIGNAL_LEXICON_CACHE.get("path") == key_path
            and float(_AI_SIGNAL_LEXICON_CACHE.get("mtime", -2.0) or -2.0) == float(mtime)
        ):
            return _AI_SIGNAL_LEXICON_CACHE

        regex_sources = list(DEFAULT_AI_SIGNAL_REGEX_PATTERNS)
        marker_hints = list(DEFAULT_AI_GROUP_MARKER_HINTS)
        source = "defaults"
        errors: List[str] = []

        if lexicon_path.exists():
            try:
                payload = json.loads(lexicon_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    regex_rows = payload.get("regex_patterns")
                    marker_rows = payload.get("group_marker_hints")
                    if isinstance(regex_rows, list):
                        regex_clean = [str(x).strip() for x in regex_rows if str(x).strip()]
                        if regex_clean:
                            regex_sources = regex_clean
                    if isinstance(marker_rows, list):
                        marker_clean = [str(x).strip() for x in marker_rows if str(x).strip()]
                        if marker_clean:
                            marker_hints = marker_clean
                    source = "file"
            except Exception as e:
                errors.append(f"lexicon_load_error: {e}")

        patterns: List[re.Pattern[str]] = []
        for raw in regex_sources:
            try:
                patterns.append(re.compile(str(raw), re.I))
            except Exception as e:
                errors.append(f"regex_compile_error({raw}): {e}")
        if not patterns:
            patterns = [re.compile(p, re.I) for p in DEFAULT_AI_SIGNAL_REGEX_PATTERNS]

        hints_unique: List[str] = []
        seen = set()
        for h in marker_hints:
            s = str(h).strip().lower()
            if not s:
                continue
            if s in seen:
                continue
            seen.add(s)
            hints_unique.append(s)
        if not hints_unique:
            hints_unique = [str(x).strip().lower() for x in DEFAULT_AI_GROUP_MARKER_HINTS if str(x).strip()]

        _AI_SIGNAL_LEXICON_CACHE.update(
            {
                "loaded": True,
                "path": key_path,
                "mtime": float(mtime),
                "source": source,
                "patterns": patterns,
                "group_marker_hints": hints_unique,
                "errors": errors,
            }
        )
        return _AI_SIGNAL_LEXICON_CACHE


def _load_title_triage_lexicon() -> Dict[str, Any]:
    lexicon_path = (REPO_ROOT / settings.title_triage_lexicon_path).resolve()
    key_path = str(lexicon_path)
    mtime = lexicon_path.stat().st_mtime if lexicon_path.exists() else -1.0
    with _TITLE_TRIAGE_LEXICON_LOCK:
        if (
            _TITLE_TRIAGE_LEXICON_CACHE.get("loaded")
            and _TITLE_TRIAGE_LEXICON_CACHE.get("path") == key_path
            and float(_TITLE_TRIAGE_LEXICON_CACHE.get("mtime", -2.0) or -2.0) == float(mtime)
        ):
            return _TITLE_TRIAGE_LEXICON_CACHE

        raw_review = list(DEFAULT_TITLE_TRIAGE_REVIEW_PATTERNS)
        raw_design = list(DEFAULT_TITLE_TRIAGE_INTERVENTION_DESIGN_PATTERNS)
        raw_action = list(DEFAULT_TITLE_TRIAGE_INTERVENTION_ACTION_PATTERNS)
        raw_obs = list(DEFAULT_TITLE_TRIAGE_OBSERVATIONAL_PATTERNS)
        source = "defaults"
        errors: List[str] = []

        if lexicon_path.exists():
            try:
                payload = json.loads(lexicon_path.read_text(encoding="utf-8"))
                if isinstance(payload, dict):
                    val = payload.get("review_protocol_patterns")
                    if isinstance(val, list):
                        vv = [str(x).strip() for x in val if str(x).strip()]
                        if vv:
                            raw_review = vv
                    val = payload.get("intervention_design_patterns")
                    if isinstance(val, list):
                        vv = [str(x).strip() for x in val if str(x).strip()]
                        if vv:
                            raw_design = vv
                    val = payload.get("intervention_action_patterns")
                    if isinstance(val, list):
                        vv = [str(x).strip() for x in val if str(x).strip()]
                        if vv:
                            raw_action = vv
                    val = payload.get("observational_patterns")
                    if isinstance(val, list):
                        vv = [str(x).strip() for x in val if str(x).strip()]
                        if vv:
                            raw_obs = vv
                    source = "file"
            except Exception as e:
                errors.append(f"title_triage_lexicon_load_error: {e}")

        def _compile_many(raw_rows: List[str], fallback_rows: Tuple[str, ...], label: str) -> List[re.Pattern[str]]:
            out: List[re.Pattern[str]] = []
            for raw in raw_rows:
                try:
                    out.append(re.compile(str(raw), re.I))
                except Exception as e:
                    errors.append(f"title_triage_{label}_regex_compile_error({raw}): {e}")
            if out:
                return out
            return [re.compile(p, re.I) for p in fallback_rows]

        review_patterns = _compile_many(raw_review, DEFAULT_TITLE_TRIAGE_REVIEW_PATTERNS, "review")
        intervention_design_patterns = _compile_many(raw_design, DEFAULT_TITLE_TRIAGE_INTERVENTION_DESIGN_PATTERNS, "intervention_design")
        intervention_action_patterns = _compile_many(raw_action, DEFAULT_TITLE_TRIAGE_INTERVENTION_ACTION_PATTERNS, "intervention_action")
        observational_patterns = _compile_many(raw_obs, DEFAULT_TITLE_TRIAGE_OBSERVATIONAL_PATTERNS, "observational")

        _TITLE_TRIAGE_LEXICON_CACHE.update(
            {
                "loaded": True,
                "path": key_path,
                "mtime": float(mtime),
                "source": source,
                "errors": errors,
                "review_patterns": review_patterns,
                "intervention_design_patterns": intervention_design_patterns,
                "intervention_action_patterns": intervention_action_patterns,
                "observational_patterns": observational_patterns,
            }
        )
        return _TITLE_TRIAGE_LEXICON_CACHE


def _norm_issn(text: str) -> str:
    raw = re.sub(r"[^0-9Xx]", "", (text or ""))
    if len(raw) != 8:
        return ""
    return f"{raw[:4]}-{raw[4:].upper()}"


def _journal_prior_score_from_zone_top(zone: str, is_top: str) -> float:
    z = str(zone or "").strip()
    top = str(is_top or "").strip() in {"1", "true", "True", "yes", "YES", "是"}
    if z == "1":
        return 1.0 if top else 0.85
    if z == "2":
        return 0.75 if top else 0.60
    if z == "3":
        return 0.45 if top else 0.30
    if z == "4":
        return 0.20 if top else 0.10
    return 0.0


def _load_journal_prior_index() -> Dict[str, Any]:
    mapping_path = (REPO_ROOT / settings.journal_mapping_csv_path).resolve()
    key_path = str(mapping_path)
    with _JOURNAL_PRIOR_LOCK:
        if (
            _JOURNAL_PRIOR_CACHE.get("loaded")
            and _JOURNAL_PRIOR_CACHE.get("path") == key_path
        ):
            return _JOURNAL_PRIOR_CACHE

        by_title: Dict[str, float] = {}
        by_issn: Dict[str, float] = {}
        if mapping_path.exists():
            try:
                with mapping_path.open("r", encoding="utf-8", newline="") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        title_norm = _norm_title(str(row.get("journal_title_norm", "")).upper())
                        if not title_norm:
                            title_norm = _norm_title(str(row.get("journal_title", "")).upper())
                        issn_norm = _norm_issn(str(row.get("issn_norm", ""))) or _norm_issn(str(row.get("issn", "")))
                        score = _journal_prior_score_from_zone_top(
                            str(row.get("cas_big_zone", "")).strip(),
                            str(row.get("is_top", "")).strip(),
                        )
                        if title_norm:
                            prev = by_title.get(title_norm, -1.0)
                            if score > prev:
                                by_title[title_norm] = score
                        if issn_norm:
                            prev = by_issn.get(issn_norm, -1.0)
                            if score > prev:
                                by_issn[issn_norm] = score
            except Exception:
                by_title = {}
                by_issn = {}

        _JOURNAL_PRIOR_CACHE.update(
            {
                "loaded": True,
                "path": key_path,
                "by_title": by_title,
                "by_issn": by_issn,
                "found": bool(by_title or by_issn),
            }
        )
        return _JOURNAL_PRIOR_CACHE


def _journal_prior_score(row: Dict[str, Any]) -> float:
    idx = _load_journal_prior_index()
    by_title = idx.get("by_title", {}) if isinstance(idx, dict) else {}
    by_issn = idx.get("by_issn", {}) if isinstance(idx, dict) else {}
    if not isinstance(by_title, dict) or not isinstance(by_issn, dict):
        return 0.0

    issn = _norm_issn(str(row.get("issn_norm", ""))) or _norm_issn(str(row.get("issn", "")))
    if issn and issn in by_issn:
        return float(by_issn.get(issn, 0.0) or 0.0)

    journal = str(row.get("journal", "")).strip()
    if not journal:
        return 0.0
    key = _norm_title(journal.upper())
    return float(by_title.get(key, 0.0) or 0.0)


def _ai_term_markers_from_groups(groups: List[List[str]]) -> List[str]:
    lexicon = _load_ai_signal_lexicon()
    patterns = lexicon.get("patterns", AI_SIGNAL_PATTERNS) if isinstance(lexicon, dict) else AI_SIGNAL_PATTERNS
    if not isinstance(patterns, list):
        patterns = AI_SIGNAL_PATTERNS
    marker_hints = lexicon.get("group_marker_hints", list(AI_GROUP_MARKER_HINTS)) if isinstance(lexicon, dict) else list(AI_GROUP_MARKER_HINTS)
    if not isinstance(marker_hints, list):
        marker_hints = list(AI_GROUP_MARKER_HINTS)

    def _is_ai_like_term(term: str) -> bool:
        t = str(term or "").strip().lower()
        if not t:
            return False
        for pat in patterns:
            if pat.search(t):
                return True
        for hint in marker_hints:
            h = str(hint).strip().lower()
            if not h:
                continue
            if len(h) <= 3:
                if re.search(rf"\b{re.escape(h)}\b", t):
                    return True
                continue
            if h in t:
                return True
        return False

    markers: List[str] = []
    seen = set()
    for g in groups:
        if not isinstance(g, list):
            continue
        for t in g:
            s = str(t or "").strip().lower()
            if not s:
                continue
            if _is_ai_like_term(s):
                if s not in seen:
                    seen.add(s)
                    markers.append(s)
    return markers[:30]


def _row_has_ai_signal(row: Dict[str, Any], groups: List[List[str]]) -> bool:
    lexicon = _load_ai_signal_lexicon()
    patterns = lexicon.get("patterns", AI_SIGNAL_PATTERNS) if isinstance(lexicon, dict) else AI_SIGNAL_PATTERNS
    if not isinstance(patterns, list):
        patterns = AI_SIGNAL_PATTERNS

    title = str(row.get("title", "")).strip()
    text = title.lower()
    if not text:
        return False
    for pat in patterns:
        if pat.search(text):
            return True
    markers = _ai_term_markers_from_groups(groups)
    for m in markers:
        if m and m in text:
            return True
    return False


def _has_ascii_alnum(term: str) -> bool:
    return bool(re.search(r"[A-Za-z0-9]", term or ""))


def _norm_expansion_term(term: str) -> str:
    s = str(term or "").strip()
    s = re.sub(r"\s+", " ", s)
    return s[:120]


def _is_lookup_seed(seed: str) -> bool:
    s = _norm_expansion_term(seed)
    if not s or (not _has_ascii_alnum(s)):
        return False
    if len(s) < 3:
        return False
    if re.fullmatch(r"[A-Za-z]{2,5}", s) and s.lower() in {"ai", "llm", "rct", "gad", "ptsd"}:
        return False
    return True


def _is_reasonable_expansion_term(term: str) -> bool:
    s = _norm_expansion_term(term)
    if not s:
        return False
    letters = re.findall(r"[A-Za-z]", s)
    if not letters:
        return False
    if re.search(r"\bai\s*\d", s, re.I):
        return False
    if re.fullmatch(r"[A-Za-z]{1,4}\s*\d{2,}", s):
        return False
    digits = re.findall(r"\d", s)
    if len(digits) > max(3, len(letters)):
        return False
    return True


def _cache_get_terms(path: Path, key: str) -> List[str]:
    cached = _cache_get(path, key)
    terms = cached.get("terms", []) if isinstance(cached, dict) else []
    if not isinstance(terms, list):
        return []
    out: List[str] = []
    seen = set()
    for t in terms:
        s = _norm_expansion_term(t)
        if not s:
            continue
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(s)
    return out


def _cache_set_terms(path: Path, key: str, terms: List[str], source: str) -> None:
    cleaned: List[str] = []
    seen = set()
    for t in terms:
        s = _norm_expansion_term(t)
        if not s:
            continue
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        cleaned.append(s)
    _cache_set(
        path,
        key,
        {
            "terms": cleaned,
            "source": source,
            "updated_at": datetime.now().isoformat(),
        },
    )


def _mesh_lookup_terms(seed: str, limit: int) -> List[str]:
    if (not settings.feature_mesh_umls_expansion_enabled) or (not _is_lookup_seed(seed)):
        return []
    cache_key = _hash_payload({"v": 1, "provider": "mesh", "seed": seed.lower().strip(), "limit": int(limit)})
    cached_terms = _cache_get_terms(EXPANSION_LOOKUP_CACHE_PATH, cache_key)
    if cached_terms:
        return cached_terms

    terms: List[str] = []
    try:
        r = requests.get(
            MESH_LOOKUP_URL,
            params={
                "label": seed.strip(),
                "match": "contains",
                "limit": max(1, min(int(limit), 12)),
            },
            headers={"User-Agent": "MetaFeasibilityAgentV2-Expansion"},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        if isinstance(data, list):
            for it in data:
                if not isinstance(it, dict):
                    continue
                label = _norm_expansion_term(it.get("label", ""))
                if label and _is_reasonable_expansion_term(label):
                    terms.append(label)
    except Exception:
        terms = []

    if terms:
        _cache_set_terms(EXPANSION_LOOKUP_CACHE_PATH, cache_key, terms, "mesh")
    return terms


def _umls_lookup_terms(seed: str, limit: int) -> List[str]:
    if (not settings.feature_mesh_umls_expansion_enabled) or (not settings.umls_api_key) or (not _is_lookup_seed(seed)):
        return []
    cache_key = _hash_payload({"v": 1, "provider": "umls", "seed": seed.lower().strip(), "limit": int(limit)})
    cached_terms = _cache_get_terms(EXPANSION_LOOKUP_CACHE_PATH, cache_key)
    if cached_terms:
        return cached_terms

    terms: List[str] = []
    try:
        r = requests.get(
            UMLS_SEARCH_URL,
            params={
                "string": seed.strip(),
                "pageSize": max(1, min(int(limit), 12)),
                "apiKey": settings.umls_api_key,
            },
            headers={"User-Agent": "MetaFeasibilityAgentV2-Expansion"},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        results = (((data or {}).get("result") or {}).get("results") or []) if isinstance(data, dict) else []
        if isinstance(results, list):
            for it in results:
                if not isinstance(it, dict):
                    continue
                ui = str(it.get("ui", "")).strip().upper()
                if ui in {"", "NONE"}:
                    continue
                name = _norm_expansion_term(it.get("name", ""))
                if name and _is_reasonable_expansion_term(name):
                    terms.append(name)
    except Exception:
        terms = []

    if terms:
        _cache_set_terms(EXPANSION_LOOKUP_CACHE_PATH, cache_key, terms, "umls")
    return terms


def _cosine_similarity_vec(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0.0 or nb <= 0.0:
        return 0.0
    return dot / (math.sqrt(na) * math.sqrt(nb))


def _rank_terms_with_embedding_neighbors(
    seed_terms: List[str],
    candidate_terms: List[str],
    *,
    top_k: int,
) -> List[str]:
    cleaned_candidates: List[str] = []
    seen = set()
    for t in candidate_terms:
        s = _norm_expansion_term(t)
        if not s:
            continue
        if not _is_reasonable_expansion_term(s):
            continue
        k = s.lower()
        if k in seen:
            continue
        seen.add(k)
        cleaned_candidates.append(s)
    if not cleaned_candidates:
        return []
    if not settings.feature_embedding_neighbor_expansion_enabled:
        return cleaned_candidates[:top_k]

    seeds = [_norm_expansion_term(t) for t in seed_terms if _norm_expansion_term(t)]
    seeds = seeds[:6]
    if not seeds:
        return cleaned_candidates[:top_k]

    try:
        from .semantic_retrieval import DashScopeSemanticClient

        client = DashScopeSemanticClient()
        if not client.ready:
            return cleaned_candidates[:top_k]

        seed_vecs = client.embed_texts(seeds, text_type="query")
        cand_vecs = client.embed_texts(cleaned_candidates, text_type="document")
        scored: List[Tuple[float, str]] = []
        for term, vec in zip(cleaned_candidates, cand_vecs):
            if not isinstance(vec, list) or not vec:
                continue
            score = max(_cosine_similarity_vec(vec, svec) for svec in seed_vecs if isinstance(svec, list) and svec)
            scored.append((float(score), term))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [t for _s, t in scored[: max(1, int(top_k))]]
    except Exception:
        return cleaned_candidates[:top_k]


def _collect_anchor_seed_phrases(anchor_rows: List[Dict[str, str]], limit: int) -> List[str]:
    terms: List[str] = []
    seen = set()
    for row in anchor_rows[:50]:
        title = str(row.get("title", "")).strip().lower()
        if not title:
            continue
        toks = re.findall(r"[a-z][a-z0-9\-]{2,}", title)
        for t in toks:
            if t in EXPANSION_STOPWORDS:
                continue
            if t in seen:
                continue
            seen.add(t)
            terms.append(t)
            if len(terms) >= limit:
                return terms
    return terms


def _build_mesh_umls_prefill_groups(
    groups: List[List[str]],
    anchor_rows: List[Dict[str, str]],
    max_terms_per_group: int,
) -> Dict[str, Any]:
    if not settings.feature_mesh_umls_expansion_enabled:
        return {
            "prefill_groups": [[] for _ in groups],
            "stats": {"mesh_terms": 0, "umls_terms": 0, "neighbor_terms": 0, "seed_phrases": 0},
        }

    seed_phrases = _collect_anchor_seed_phrases(anchor_rows, limit=int(settings.expansion_seed_phrase_limit))
    stats = {"mesh_terms": 0, "umls_terms": 0, "neighbor_terms": 0, "seed_phrases": len(seed_phrases)}
    prefill_groups: List[List[str]] = []

    for group in groups:
        seeds: List[str] = []
        seen_seed = set()
        for t in group[:6]:
            s = _norm_expansion_term(t)
            if not s:
                continue
            k = s.lower()
            if k in seen_seed:
                continue
            seen_seed.add(k)
            seeds.append(s)

        candidates: List[str] = []
        for seed in seeds[:4]:
            mesh_terms = _mesh_lookup_terms(seed, int(settings.mesh_lookup_limit))
            umls_terms = _umls_lookup_terms(seed, int(settings.umls_lookup_limit))
            stats["mesh_terms"] += len(mesh_terms)
            stats["umls_terms"] += len(umls_terms)
            candidates.extend(mesh_terms)
            candidates.extend(umls_terms)

        # Let embedding choose neighbors from authoritative terms first, then optional anchor phrases.
        candidate_pool = list(candidates)
        if seed_phrases:
            candidate_pool.extend(seed_phrases[:60])
        ranked = _rank_terms_with_embedding_neighbors(
            seeds,
            candidate_pool,
            top_k=max(
                int(settings.expansion_neighbor_top_k),
                int(max_terms_per_group),
            ),
        )

        cleaned: List[str] = []
        seen = set()
        seed_set = {s.lower() for s in seeds}
        for t in ranked:
            s = _norm_expansion_term(t)
            if not s:
                continue
            k = s.lower()
            if k in seed_set or k in seen:
                continue
            seen.add(k)
            cleaned.append(s)
            if len(cleaned) >= int(max_terms_per_group):
                break
        stats["neighbor_terms"] += len(cleaned)
        prefill_groups.append(cleaned)

    return {"prefill_groups": prefill_groups, "stats": stats}


def _ensure_output_dir() -> None:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)


def _ensure_cache_dir() -> None:
    if settings.feature_result_cache_enabled:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _load_json_cache(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_json_cache(path: Path, data: Dict[str, Any]) -> None:
    try:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        return


def _cache_get(path: Path, key: str) -> Dict[str, Any]:
    if (not settings.feature_result_cache_enabled) or (not key):
        return {}
    _ensure_cache_dir()
    with _CACHE_LOCK:
        data = _load_json_cache(path)
        val = data.get(key, {})
        return val if isinstance(val, dict) else {}


def _cache_set(path: Path, key: str, value: Dict[str, Any]) -> None:
    if (not settings.feature_result_cache_enabled) or (not key) or (not isinstance(value, dict)):
        return
    _ensure_cache_dir()
    with _CACHE_LOCK:
        data = _load_json_cache(path)
        data[key] = value
        # Keep cache bounded to avoid unbounded growth.
        if len(data) > 5000:
            keys = sorted(data.keys())
            for k in keys[: max(0, len(data) - 5000)]:
                data.pop(k, None)
        _save_json_cache(path, data)


def _hash_payload(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _extract_json(text: str) -> Dict[str, Any]:
    text = (text or "").strip()
    if not text:
        return {}
    # Fast path: whole output is JSON
    try:
        return json.loads(text)
    except Exception:
        pass
    # Fallback: parse last {...} block
    idx = text.rfind("{")
    if idx >= 0:
        try:
            return json.loads(text[idx:])
        except Exception:
            return {}
    return {}


def _expand_group_terms(terms: List[str]) -> List[str]:
    out: List[str] = []
    seen = set()
    for t in terms:
        k = t.lower()
        if k not in seen:
            seen.add(k)
            out.append(t)

    joined = " ".join(out).lower()
    for triggers, expansions in BUILTIN_GROUP_EXPANSIONS:
        trigger_hit = False
        for trig in triggers:
            tl = trig.lower()
            if tl in joined:
                trigger_hit = True
                break
        if not trigger_hit:
            continue
        for exp in expansions:
            lk = exp.lower()
            if lk in seen:
                continue
            seen.add(lk)
            out.append(exp)
    return out


def _prune_cross_group_overlap(groups: List[List[str]]) -> List[List[str]]:
    out: List[List[str]] = []
    used = set()
    for g in groups:
        if not g:
            continue
        kept: List[str] = []
        local = set()
        for i, term in enumerate(g):
            s = str(term or "").strip()
            if not s:
                continue
            k = s.lower()
            if k in local:
                continue
            # Always keep the first seed term to preserve user intent.
            if i > 0 and k in used:
                continue
            local.add(k)
            kept.append(s)
        if not kept:
            continue
        out.append(kept)
        for t in kept:
            used.add(t.lower())
    return out


def _normalize_topic_groups(topic_groups: Any) -> List[List[str]]:
    if not isinstance(topic_groups, list):
        raise ValueError("topic_groups must be a list of groups")

    normalized: List[List[str]] = []
    for g in topic_groups:
        if isinstance(g, str):
            terms = [x.strip() for x in g.split("|") if x.strip()]
        elif isinstance(g, list):
            terms = [str(x).strip() for x in g if str(x).strip()]
        else:
            raise ValueError("each group must be string or list")

        dedup_terms: List[str] = []
        seen = set()
        for t in terms:
            k = t.lower()
            if k not in seen:
                seen.add(k)
                dedup_terms.append(t)
        dedup_terms = _expand_group_terms(dedup_terms)
        if dedup_terms:
            normalized.append(dedup_terms)

    if len(normalized) < 2:
        raise ValueError("at least 2 non-empty topic groups are required")
    normalized = _prune_cross_group_overlap(normalized[:6])
    if len(normalized) < 2:
        raise ValueError("at least 2 non-empty topic groups are required after overlap pruning")
    return normalized


def _resolve_safe_path(path: str) -> Path:
    p = (REPO_ROOT / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    if REPO_ROOT.resolve() not in p.parents and p != REPO_ROOT.resolve():
        raise ValueError("path is outside repository")
    return p


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _read_top_csv_rows(path: Path, limit: int = 10) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if i >= limit:
                break
            rows.append(dict(row))
    return rows


def _read_csv_rows(path: Path, limit: Optional[int] = None) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    rows: List[Dict[str, str]] = []
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if limit is not None and i >= limit:
                break
            rows.append(dict(row))
    return rows


def _count_match_rows(dedup_path: Path, min_groups: int) -> int:
    rows = _read_csv_rows(dedup_path, limit=None)
    if not rows:
        return 0
    n = 0
    for row in rows:
        try:
            mg = int(row.get("match_groups", 0) or 0)
        except Exception:
            mg = 0
        if mg >= min_groups:
            n += 1
    return n


def _read_match_group_rows(dedup_path: Path, min_groups: int, limit: int = 12) -> List[Dict[str, str]]:
    rows = _read_csv_rows(dedup_path, limit=None)
    if not rows:
        return []
    out: List[Dict[str, str]] = []
    for row in rows:
        try:
            mg = int(row.get("match_groups", 0) or 0)
        except Exception:
            mg = 0
        if mg >= min_groups:
            out.append(dict(row))
            if len(out) >= limit:
                break
    return out


def _extract_db_counts(counts: Dict[str, Any], db: str) -> Dict[str, int]:
    d = counts.get(db, {}) if isinstance(counts, dict) else {}
    def _to_int(v: Any) -> int:
        try:
            return int(v)
        except Exception:
            return -1
    return {
        "broad": _to_int(d.get("broad", {}).get("count", -1)),
        "meta": _to_int(d.get("meta", {}).get("count", -1)),
        "intervention": _to_int(d.get("intervention", {}).get("count", -1)),
    }


def _decide_label(
    pubmed: Dict[str, int],
    epmc: Dict[str, int],
    strict_count: int,
    dedup_unique: int,
    medium_plus_count: int,
) -> Tuple[str, List[str]]:
    evidence = max(pubmed.get("intervention", -1), epmc.get("intervention", -1))
    competition = max(pubmed.get("meta", -1), epmc.get("meta", -1))
    # When strict is too hard (often due language mismatch in one group), use medium+ as backup focus proxy.
    focus_proxy = strict_count if strict_count > 0 else int(round(medium_plus_count * 0.35))

    reasons: List[str] = []
    reasons.append(f"evidence_proxy={evidence}")
    reasons.append(f"competition_proxy={competition}")
    reasons.append(f"strict_candidates={strict_count}")
    reasons.append(f"medium_plus_candidates={medium_plus_count}")
    reasons.append(f"focus_proxy={focus_proxy}")
    reasons.append(f"dedup_unique={dedup_unique}")

    if evidence < 8 and focus_proxy < 8:
        return "No-Go", reasons + ["intervention evidence too sparse"]
    if competition >= 8:
        if focus_proxy >= 20 and evidence >= 20:
            return "Revise", reasons + ["saturated area; narrowing is required"]
        return "Revise", reasons + ["competition high relative to feasible evidence"]
    if evidence >= 20 and focus_proxy >= 15:
        return "Go", reasons + ["sufficient evidence and acceptable focus fit"]
    if evidence >= 12 and medium_plus_count >= 30:
        return "Revise", reasons + ["strict gate likely too hard; medium+ pool suggests feasible direction"]
    return "Revise", reasons + ["evidence exists but focus should be tightened"]


def probe_topic_v2(
    topic_groups: Any,
    from_year: Optional[int] = None,
    top_n: Optional[int] = None,
    tag: Optional[str] = None,
) -> Dict[str, Any]:
    _ensure_output_dir()
    groups = _normalize_topic_groups(topic_groups)

    from_year = int(from_year or settings.default_from_year)
    top_n = int(top_n or settings.default_top_n)
    top_n = max(20, min(top_n, 300))

    base_slug = slugify(tag or "_".join(g[0] for g in groups[:3]))
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_prefix = OUTPUTS_DIR / f"{base_slug}_v2_{ts}"

    cmd: List[str] = [
        sys.executable,
        str(PROBE_SCRIPT),
    ]
    for g in groups:
        cmd.extend(["--group", "|".join(g)])
    cmd.extend(
        [
            "--from-year",
            str(from_year),
            "--top-n",
            str(top_n),
            "--out-prefix",
            str(out_prefix),
        ]
    )

    if not PROBE_SCRIPT.exists():
        raise FileNotFoundError(f"probe script missing: {PROBE_SCRIPT}")

    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=240,
    )

    parsed = _extract_json(proc.stdout)
    if proc.returncode != 0:
        return {
            "ok": False,
            "command": cmd,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
            "error": "probe script failed",
        }

    if not parsed:
        return {
            "ok": False,
            "command": cmd,
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-4000:],
            "error": "probe finished but no JSON payload found",
        }

    counts_path = _resolve_safe_path(parsed.get("counts_path", ""))
    summary_path = _resolve_safe_path(parsed.get("summary_path", ""))
    strict_path = _resolve_safe_path(parsed.get("strict_path", ""))
    dedup_path = _resolve_safe_path(parsed.get("dedup_path", ""))

    counts = _read_json(counts_path)
    pubmed = _extract_db_counts(counts, "pubmed")
    epmc = _extract_db_counts(counts, "europepmc")
    errors = counts.get("errors", {}) if isinstance(counts, dict) else {}

    dedup_unique = int(parsed.get("unique_dedup", 0) or 0)
    strict_count = int(parsed.get("strict_match_all_groups", 0) or 0)
    medium_plus_threshold = max(2, len(groups) - 1)
    medium_plus_count = _count_match_rows(dedup_path, min_groups=medium_plus_threshold)
    strict_ratio = round(strict_count / dedup_unique, 4) if dedup_unique else 0.0
    medium_plus_ratio = round(medium_plus_count / dedup_unique, 4) if dedup_unique else 0.0

    label, reasons = _decide_label(pubmed, epmc, strict_count, dedup_unique, medium_plus_count)

    strict_preview = _read_top_csv_rows(strict_path, limit=12)
    preview_source = "strict"
    if not strict_preview:
        strict_preview = _read_match_group_rows(dedup_path, min_groups=medium_plus_threshold, limit=12)
        if strict_preview:
            preview_source = "medium_plus"

    return {
        "ok": True,
        "command": cmd,
        "from_year": from_year,
        "top_n": top_n,
        "topic_groups": groups,
        "files": {
            "counts": str(counts_path.relative_to(REPO_ROOT)),
            "summary": str(summary_path.relative_to(REPO_ROOT)),
            "strict_candidates": str(strict_path.relative_to(REPO_ROOT)),
            "raw": parsed.get("raw_path", ""),
            "dedup": str(dedup_path.relative_to(REPO_ROOT)),
        },
        "metrics": {
            "pubmed": pubmed,
            "europepmc": epmc,
            "dedup_unique": dedup_unique,
            "strict_count": strict_count,
            "strict_ratio": strict_ratio,
            "medium_plus_count": medium_plus_count,
            "medium_plus_ratio": medium_plus_ratio,
            "medium_plus_threshold": medium_plus_threshold,
            "source_errors": errors,
            "decision_hint": label,
            "decision_reasons": reasons,
            "candidate_preview_source": preview_source,
        },
        "strict_preview": strict_preview,
    }


def read_artifact(path: str, max_chars: int = 12000) -> Dict[str, Any]:
    p = _resolve_safe_path(path)
    if not p.exists():
        return {"ok": False, "error": f"file not found: {path}"}
    text = p.read_text(encoding="utf-8", errors="ignore")
    if len(text) > max_chars:
        text = text[:max_chars] + "\n... [truncated]"
    return {
        "ok": True,
        "path": str(p.relative_to(REPO_ROOT)),
        "content": text,
    }


def list_recent_runs(limit: int = 10) -> Dict[str, Any]:
    _ensure_output_dir()
    items = []
    summaries = sorted(OUTPUTS_DIR.glob("*_summary.md"), key=lambda x: x.stat().st_mtime, reverse=True)
    for p in summaries[: max(1, min(limit, 50))]:
        stem = p.name[: -len("_summary.md")]
        counts = OUTPUTS_DIR / f"{stem}_counts.json"
        strict = OUTPUTS_DIR / f"{stem}_strict_candidates.csv"
        item = {
            "run": stem,
            "summary": str(p.relative_to(REPO_ROOT)),
            "counts": str(counts.relative_to(REPO_ROOT)) if counts.exists() else "",
            "strict_candidates": str(strict.relative_to(REPO_ROOT)) if strict.exists() else "",
            "updated_at": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
        }
        items.append(item)
    return {"ok": True, "runs": items}


STOP_TOKENS = {
    "meta分析",
    "meta",
    "analysis",
    "帮我",
    "评估",
    "判断",
    "是否值得做",
    "可行性",
    "可以吗",
    "研究",
    "题目",
    "方向",
}

TOPIC_SYNONYM_MAP: List[Tuple[List[str], List[str]]] = [
    (
        ["校园霸凌", "校园欺凌", "school bullying", "peer victimization", "bullying"],
        ["school bullying", "bullying", "peer victimization"],
    ),
    (
        ["旁观者效应", "旁观者", "防御者", "bystander", "defender", "defending"],
        ["bystander", "bystander effect", "defender", "defending behavior"],
    ),
    (
        ["小学生", "小学", "儿童", "children", "child", "elementary school", "primary school", "pupil"],
        ["primary school", "elementary school", "children", "child", "pupil"],
    ),
    (
        ["中学生", "初中生", "青少年", "adolescent", "adolescence", "middle school", "junior high school", "secondary school", "teenager"],
        ["adolescent", "adolescence", "middle school", "junior high school", "secondary school", "teenager", "youth"],
    ),
    (
        ["高中生", "high school", "senior high school", "secondary school student"],
        ["high school", "senior high school", "secondary school"],
    ),
    (
        ["聊天机器人", "ai咨询师", "ai心理咨询", "llm", "chatbot", "conversational agent", "chatgpt", "generative ai"],
        ["chatbot", "conversational agent", "LLM", "ChatGPT", "generative AI"],
    ),
    (
        ["心理咨询", "心理健康", "抑郁", "焦虑", "mental health", "depression", "anxiety", "counseling"],
        ["mental health", "depression", "anxiety", "counseling"],
    ),
]

INTERVENTION_FOCUS_GROUP = [
    "intervention",
    "program",
    "trial",
    "randomized",
    "effectiveness",
]


def _fmt_count(v: Any) -> str:
    try:
        n = int(v)
    except Exception:
        return "N/A"
    if n < 0:
        return "N/A"
    return str(n)


def _event(
    emit_stage: Optional[Callable[[Dict[str, Any]], None]],
    stage: str,
    message: str,
    status: str = "running",
    data: Optional[Dict[str, Any]] = None,
) -> None:
    if not emit_stage:
        return
    payload: Dict[str, Any] = {
        "type": "stage",
        "stage": stage,
        "status": status,
        "message": message,
    }
    if data is not None:
        payload["data"] = data
    emit_stage(payload)


def _topic_groups_from_text(topic_text: str) -> List[List[str]]:
    raw = (topic_text or "").strip()
    if not raw:
        raise ValueError("topic_text is empty")

    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    line_groups: List[List[str]] = []
    if len(lines) >= 2 and any(("|" in ln or "｜" in ln) for ln in lines):
        for ln in lines:
            parts = [x.strip() for x in re.split(r"[|｜]", ln) if x.strip()]
            if parts:
                line_groups.append(parts)
        if len(line_groups) >= 2:
            return _normalize_topic_groups(line_groups)

    split_pat = r"[+\n,，;；/、]+"
    if re.search(r"[\u4e00-\u9fff]", raw):
        # For CJK mixed inputs, users often separate concepts by spaces.
        split_pat = r"[+\n,，;；/、\s]+"
    tokens = [x.strip() for x in re.split(split_pat, raw) if x.strip()]
    cleaned: List[str] = []
    seen = set()
    for tk in tokens:
        t = tk.strip().strip("()[]{}")
        if not t or t in STOP_TOKENS:
            continue
        if len(t) <= 1:
            continue
        k = t.lower()
        if k in seen:
            continue
        seen.add(k)
        cleaned.append(t)

    if len(cleaned) < 2:
        matched: List[str] = []
        raw_l = raw.lower()
        for keys, _syns in TOPIC_SYNONYM_MAP:
            for k in keys:
                if k.lower() in raw_l:
                    matched.append(k)
                    break
        dedup_matched: List[str] = []
        seen_m = set()
        for m in matched:
            km = m.lower()
            if km in seen_m:
                continue
            seen_m.add(km)
            dedup_matched.append(m)
        if len(dedup_matched) >= 2:
            cleaned = dedup_matched

    if len(cleaned) < 2:
        parts = [x.strip() for x in re.split(r"\s+", raw) if x.strip()]
        cleaned = []
        seen.clear()
        for p in parts:
            if len(p) <= 1:
                continue
            k = p.lower()
            if k in seen:
                continue
            seen.add(k)
            cleaned.append(p)

    if len(cleaned) < 2:
        raise ValueError("unable to parse at least 2 topic groups from text")

    out: List[List[str]] = []
    for tk in cleaned[:6]:
        added = False
        lk = tk.lower()
        for keys, syns in TOPIC_SYNONYM_MAP:
            if any((k in lk) or (lk in k) for k in keys):
                group = [tk] + syns
                out.append(group)
                added = True
                break
        if not added:
            out.append([tk])

    return _normalize_topic_groups(out)


def _collect_anchor_rows_from_probe(
    probe_result: Dict[str, Any],
    *,
    group_count: int,
    limit: int = 40,
) -> List[Dict[str, str]]:
    files = (probe_result.get("files") or {}) if isinstance(probe_result, dict) else {}
    strict_path = str(files.get("strict_candidates", "")).strip()
    dedup_path = str(files.get("dedup", "")).strip()

    rows: List[Dict[str, str]] = []
    if strict_path:
        strict_p = _resolve_safe_path(strict_path)
        rows.extend(_read_top_csv_rows(strict_p, limit=limit))
    if len(rows) < limit and dedup_path:
        dedup_p = _resolve_safe_path(dedup_path)
        fallback = _read_match_group_rows(
            dedup_p,
            min_groups=max(2, int(group_count) - 1),
            limit=max(0, limit - len(rows)),
        )
        rows.extend(fallback)

    out: List[Dict[str, str]] = []
    seen = set()
    for r in rows:
        title = str(r.get("title", "")).strip()
        if not title:
            continue
        key = _norm_title(title)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "title": title,
                "year": str(r.get("year", "")).strip(),
                "journal": str(r.get("journal", "")).strip(),
            }
        )
        if len(out) >= limit:
            break
    return out


def _llm_expand_topic_groups_open(
    *,
    topic_text: str,
    groups: List[List[str]],
    anchor_rows: List[Dict[str, str]],
    max_terms_per_group: int,
    timeout_sec: int,
) -> Dict[str, Any]:
    anchor_sig = [
        {
            "title": _norm_title(str(r.get("title", ""))),
            "year": str(r.get("year", "")).strip(),
        }
        for r in anchor_rows[:30]
    ]
    cache_key = _hash_payload(
        {
            "v": 4,
            "topic_text": (topic_text or "").strip()[:1200],
            "groups": groups,
            "anchor_sig": anchor_sig,
            "max_terms_per_group": int(max_terms_per_group),
            "feature_mesh_umls_expansion_enabled": bool(settings.feature_mesh_umls_expansion_enabled),
            "feature_embedding_neighbor_expansion_enabled": bool(settings.feature_embedding_neighbor_expansion_enabled),
        }
    )
    cached = _cache_get(EXPANSION_CACHE_PATH, cache_key)
    cached_groups = cached.get("expanded_groups", []) if isinstance(cached, dict) else []
    if isinstance(cached_groups, list) and cached_groups:
        return {
            "ok": bool(cached.get("ok", True)),
            "error": str(cached.get("error", "")),
            "expanded_groups": cached_groups,
            "added_terms": int(cached.get("added_terms", 0) or 0),
            "cache_hit": True,
            "prefill_added_terms": int(cached.get("prefill_added_terms", 0) or 0),
            "llm_added_terms": int(cached.get("llm_added_terms", 0) or 0),
            "mesh_umls_prefill_stats": cached.get("mesh_umls_prefill_stats", {}),
            "raw_group_count": int(cached.get("raw_group_count", 0) or 0),
            "raw_response_keys": cached.get("raw_response_keys", []),
        }

    prefill = _build_mesh_umls_prefill_groups(groups, anchor_rows, max_terms_per_group=int(max_terms_per_group))
    prefill_groups = prefill.get("prefill_groups", []) if isinstance(prefill, dict) else []
    if not isinstance(prefill_groups, list) or len(prefill_groups) != len(groups):
        prefill_groups = [[] for _ in groups]
    prefill_stats = prefill.get("stats", {}) if isinstance(prefill, dict) else {}

    llm_enabled = bool(settings.feature_open_llm_expansion_enabled and settings.openai_api_key)

    from .llm_client import LLMClient

    payload: Dict[str, Any] = {
        "task": "open_content_query_expansion",
        "topic_text": (topic_text or "").strip()[:1200],
        "seed_groups": [
            {"group_id": idx + 1, "seed_terms": [str(t).strip() for t in g if str(t).strip()]}
            for idx, g in enumerate(groups)
        ],
        "anchor_candidates": anchor_rows[:30],
        "mesh_umls_prefill_terms": prefill_groups,
        "guideline": (
            "Expand terms creatively and broadly for retrieval recall. "
            "Do not be conservative on content, but keep each group semantically coherent. "
            "Keep original seed terms unchanged; append new terms. "
            "Prefer MeSH/UMLS-style canonical terms when they are relevant."
        ),
        "output_schema": {
            "groups": [
                {
                    "group_id": 1,
                    "terms": ["term1", "term2", "term3"],
                    "notes": "why these terms help recall",
                }
            ]
        },
        "rule": "Return strict JSON only. No markdown fences.",
    }
    messages = [
        {
            "role": "system",
            "content": (
                "You are a retrieval query expansion specialist. "
                "Content should be flexible and creative. "
                "Only format is constrained: strict JSON following the schema."
            ),
        },
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
    ]

    parsed: Dict[str, Any] = {}
    llm_error = ""
    try:
        if llm_enabled:
            client = LLMClient()
            resp = client.chat(messages, [], timeout_sec=int(timeout_sec))
            parsed = _extract_first_json_object(resp.get("content", ""))
    except Exception as e:
        llm_error = str(e)

    raw_groups = parsed.get("groups", []) if isinstance(parsed, dict) else []
    if not isinstance(raw_groups, list):
        raw_groups = []

    by_gid: Dict[int, List[str]] = {}
    for item in raw_groups:
        if not isinstance(item, dict):
            continue
        gid = _int_or(item.get("group_id"), 0)
        if gid < 1 or gid > len(groups):
            continue
        terms = item.get("terms", [])
        if not isinstance(terms, list):
            continue
        cleaned: List[str] = []
        seen = set()
        for t in terms:
            s = str(t).strip()
            if not s:
                continue
            k = s.lower()
            if k in seen:
                continue
            seen.add(k)
            cleaned.append(s)
        if cleaned:
            by_gid[gid] = cleaned

    expanded_groups: List[List[str]] = []
    prefill_added_terms = 0
    llm_added_terms = 0
    for idx, g in enumerate(groups, start=1):
        merged: List[str] = []
        seen = set()
        for t in g:
            s = str(t).strip()
            if not s:
                continue
            k = s.lower()
            if k in seen:
                continue
            seen.add(k)
            merged.append(s)
        for t in prefill_groups[idx - 1] if idx - 1 < len(prefill_groups) else []:
            k = str(t).strip().lower()
            if not k or k in seen:
                continue
            seen.add(k)
            merged.append(str(t).strip())
            prefill_added_terms += 1
        for t in by_gid.get(idx, []):
            k = t.lower()
            if k in seen:
                continue
            seen.add(k)
            merged.append(t)
            llm_added_terms += 1
        expanded_groups.append(merged[: max(4, int(max_terms_per_group))])

    expanded_groups = _prune_cross_group_overlap(expanded_groups)

    added_terms = int(prefill_added_terms + llm_added_terms)
    ok = bool((llm_enabled and not llm_error) or prefill_added_terms > 0)
    error = llm_error
    if (not llm_enabled) and prefill_added_terms <= 0:
        error = "llm expansion disabled or api key missing"

    result = {
        "ok": ok,
        "error": error,
        "expanded_groups": expanded_groups,
        "added_terms": added_terms,
        "cache_hit": False,
        "prefill_added_terms": int(prefill_added_terms),
        "llm_added_terms": int(llm_added_terms),
        "mesh_umls_prefill_stats": prefill_stats if isinstance(prefill_stats, dict) else {},
        "raw_group_count": len(raw_groups),
        "raw_response_keys": sorted(list(parsed.keys())) if isinstance(parsed, dict) else [],
    }
    _cache_set(EXPANSION_CACHE_PATH, cache_key, result)

    return result


def _tighten_groups(groups: List[List[str]]) -> List[List[str]]:
    tightened = [list(g) for g in groups[:6]]
    flat = " ".join([t.lower() for g in tightened for t in g])
    has_intervention = bool(
        re.search(r"\b(intervention|trial|random|program|rct|effect|efficacy)\b", flat)
    ) or ("干预" in flat) or ("随机" in flat)
    if not has_intervention and len(tightened) < 6:
        tightened.append(INTERVENTION_FOCUS_GROUP[:])
    return _normalize_topic_groups(tightened)


def _extract_title_rows(csv_path: str, limit: int = 8) -> List[Dict[str, str]]:
    p = _resolve_safe_path(csv_path)
    rows = _read_top_csv_rows(p, limit=limit)
    out: List[Dict[str, str]] = []
    for row in rows:
        out.append(
            {
                "title": str(row.get("title", "")).strip(),
                "year": str(row.get("year", "")).strip(),
                "journal": str(row.get("journal", "")).strip(),
                "url": str(row.get("url", "")).strip(),
            }
        )
    return out


def _int_or(v: Any, default: int = 0) -> int:
    try:
        return int(v)
    except Exception:
        return default


def _record_id(row: Dict[str, str]) -> str:
    doi = str(row.get("doi", "")).strip().lower()
    pmid = str(row.get("pmid", "")).strip()
    title = str(row.get("title", "")).strip()
    if doi:
        return f"doi:{doi}"
    if pmid:
        return f"pmid:{pmid}"
    return f"title:{_norm_title(title)}"


def _classify_candidate_row(row: Dict[str, str]) -> Dict[str, str]:
    title = str(row.get("title", "")).strip()
    text = title.lower()
    lexicon = _load_title_triage_lexicon()
    review_patterns = lexicon.get("review_patterns", []) if isinstance(lexicon, dict) else []
    intervention_design_patterns = lexicon.get("intervention_design_patterns", []) if isinstance(lexicon, dict) else []
    intervention_action_patterns = lexicon.get("intervention_action_patterns", []) if isinstance(lexicon, dict) else []
    observational_patterns = lexicon.get("observational_patterns", []) if isinstance(lexicon, dict) else []

    def _matched(patterns: Any) -> bool:
        if not isinstance(patterns, list):
            return False
        for pat in patterns:
            try:
                if pat.search(text):
                    return True
            except Exception:
                continue
        return False

    hit_review = _matched(review_patterns)
    hit_intervention_design = _matched(intervention_design_patterns)
    hit_intervention_action = _matched(intervention_action_patterns)
    hit_observational = _matched(observational_patterns)

    if hit_review:
        return {
            "class_label": "review_or_protocol",
            "priority": "C",
            "action": "排除原始效应池（保留做背景）",
            "reason": "标题命中综述/Meta/协议类词库",
        }

    # Precision-first intervention detection: design cues are mandatory.
    if hit_intervention_design and (hit_intervention_action or not hit_observational):
        return {
            "class_label": "likely_intervention_effect",
            "priority": "A",
            "action": "优先读摘要与方法（潜在可纳入）",
            "reason": "标题命中干预研究设计词（随机/对照/试验）",
        }

    if hit_observational and not hit_intervention_design:
        return {
            "class_label": "observational_or_non_effect",
            "priority": "C",
            "action": "低优先（通常不用于干预效应合并）",
            "reason": "标题命中观察性/机制/非效果设计词库",
        }

    if hit_intervention_action and (not hit_intervention_design):
        return {
            "class_label": "uncertain_need_abstract",
            "priority": "B",
            "action": "先归背景阅读（摘要若见干预+对照再升级）",
            "reason": "标题有干预语义但缺少明确研究设计词，需摘要确认",
        }

    return {
        "class_label": "uncertain_need_abstract",
        "priority": "B",
        "action": "先归背景阅读（摘要若见干预+对照再升级）",
        "reason": "标题信息不足，先按背景阅读处理，待摘要出现明确干预与对照后再上调",
    }


def _priority_score(p: str) -> int:
    return {"A": 3, "B": 2, "C": 1}.get((p or "").strip().upper(), 0)


def _priority_score_norm(p: str) -> float:
    return max(0.0, min(1.0, float(_priority_score(p)) / 3.0))


def _verdict_bucket(v: str) -> int:
    vv = str(v or "").strip().lower()
    if vv == "include_candidate":
        return 3
    if vv == "background_only":
        return 2
    if vv == "exclude":
        return 1
    return 0


def _class_bucket(c: str) -> int:
    cc = str(c or "").strip().lower()
    if cc == "likely_intervention_effect":
        return 3
    if cc == "uncertain_need_abstract":
        return 2
    if cc == "observational_or_non_effect":
        return 1
    if cc == "review_or_protocol":
        return 0
    return 0


def _year_recency_norm(year_num: int, from_year_ref: int) -> float:
    current_year = int(datetime.now().year)
    base = max(1990, min(current_year, int(from_year_ref)))
    y = int(year_num or 0)
    if y <= base:
        return 0.0
    denom = max(1, current_year - base)
    return max(0.0, min(1.0, float(y - base) / float(denom)))


def _extract_first_json_object(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", raw)
    if not m:
        return {}
    try:
        data = json.loads(m.group(0))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _select_candidate_pool_rows(
    strict_csv_path: str,
    dedup_csv_path: str,
    group_count: int,
    min_rows: int,
    fallback_min_groups: Optional[int] = None,
) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
    strict_p = _resolve_safe_path(strict_csv_path) if strict_csv_path else Path("")
    strict_rows = _read_csv_rows(strict_p, limit=None) if strict_csv_path else []
    pool_meta: Dict[str, Any] = {
        "pool_source": "strict",
        "pool_threshold": group_count,
        "pool_rows": len(strict_rows),
    }
    if len(strict_rows) >= min_rows:
        return strict_rows, pool_meta

    if not dedup_csv_path:
        return strict_rows, pool_meta

    dedup_p = _resolve_safe_path(dedup_csv_path)
    dedup_rows = _read_csv_rows(dedup_p, limit=None)
    if fallback_min_groups is None:
        fallback_threshold = max(2, group_count - 1)
    else:
        try:
            fallback_threshold = int(fallback_min_groups)
        except Exception:
            fallback_threshold = max(2, group_count - 1)
        fallback_threshold = max(1, min(group_count, fallback_threshold))
    fallback_rows: List[Dict[str, str]] = []
    for row in dedup_rows:
        mg = _int_or(row.get("match_groups"), 0)
        if mg >= fallback_threshold:
            fallback_rows.append(row)

    if len(fallback_rows) > len(strict_rows):
        return fallback_rows, {
            "pool_source": "fallback_medium_plus",
            "pool_threshold": fallback_threshold,
            "pool_rows": len(fallback_rows),
            "strict_rows": len(strict_rows),
        }
    return strict_rows, pool_meta


def _triage_prompt_payload(
    groups: List[List[str]],
    context_text: str,
    batch_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "task": "meta_feasibility_triage",
        "topic_groups": groups,
        "labels": [
            "likely_intervention_effect",
            "uncertain_need_abstract",
            "observational_or_non_effect",
            "review_or_protocol",
        ],
        "priority_map": {"A": "higher priority", "B": "medium", "C": "low"},
        "rows": batch_rows,
        "output_schema": {
            "items": [
                {
                    "id": "row-id",
                    "label": "likely_intervention_effect|uncertain_need_abstract|observational_or_non_effect|review_or_protocol",
                    "priority": "A|B|C",
                    "verdict": "include_candidate|background_only|exclude",
                    "confidence": "high|medium|low",
                    "reason": "one short sentence",
                    "reason_cn": "一句中文理由（给研究者看）",
                    "title_zh": "中文标题（简洁）",
                    "abstract_zh": "中文摘要要点（不超过80字）",
                }
            ]
        },
        "rule": "Return strict JSON only. Do not include markdown fences.",
    }
    ctx = (context_text or "").strip()
    if ctx:
        payload["context"] = ctx[:1000]
    return payload


def _call_llm_triage_batch(
    *,
    groups: List[List[str]],
    context_text: str,
    batch_rows: List[Dict[str, Any]],
    timeout_sec: Optional[int] = None,
) -> Dict[str, Any]:
    from .llm_client import LLMClient

    prompt = _triage_prompt_payload(groups, context_text, batch_rows)
    messages = [
        {
            "role": "system",
            "content": (
                "You are a strict JSON classifier for meta-analysis candidate triage. "
                "Always output strict JSON only. "
                "Provide researcher-friendly Chinese fields: reason_cn/title_zh/abstract_zh. "
                "If uncertain, still provide your best verdict and confidence."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(prompt, ensure_ascii=False),
        },
    ]
    try:
        client = LLMClient()
        resp = client.chat(messages, [], timeout_sec=int(timeout_sec or settings.llm_triage_timeout_sec))
        parsed = _extract_first_json_object(resp.get("content", ""))
    except Exception as e:
        return {"ok": False, "items_by_id": {}, "error": str(e)}

    items = parsed.get("items", []) if isinstance(parsed, dict) else []
    if not isinstance(items, list):
        return {"ok": False, "items_by_id": {}, "error": "invalid_llm_json"}

    by_id: Dict[str, Dict[str, Any]] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        rid = str(it.get("id", "")).strip()
        if not rid:
            continue
        by_id[rid] = it
    return {"ok": True, "items_by_id": by_id, "error": ""}


def _apply_triage_item_to_row(row: Dict[str, Any], it: Dict[str, Any], groups: List[List[str]]) -> Tuple[bool, int, int]:
    llm_priority = str(it.get("priority", "")).strip().upper()
    llm_label = str(it.get("label", "")).strip()
    llm_reason = str(it.get("reason", "")).strip()
    llm_reason_cn = str(it.get("reason_cn", "")).strip()
    llm_title_zh = str(it.get("title_zh", "")).strip()
    llm_abstract_zh = str(it.get("abstract_zh", "")).strip()
    llm_verdict = str(it.get("verdict", "")).strip().lower()
    llm_conf = str(it.get("confidence", "")).strip().lower()
    if llm_priority not in {"A", "B", "C"}:
        return False, 0, 0

    row["llm_priority"] = llm_priority
    row["llm_label"] = llm_label
    row["llm_reason"] = llm_reason
    if llm_reason_cn:
        row["reason_zh"] = llm_reason_cn
    if llm_title_zh:
        row["title_zh"] = llm_title_zh
    if llm_abstract_zh:
        row["abstract_zh"] = llm_abstract_zh
    if llm_verdict in {"include_candidate", "background_only", "exclude"}:
        row["verdict"] = llm_verdict
    if llm_conf in {"high", "medium", "low"}:
        row["verdict_confidence"] = llm_conf

    old_p = str(row.get("priority", "")).strip().upper() or "B"
    mg = _int_or(row.get("match_groups"), 0)
    new_p = old_p
    # Conservative fusion: only promote with enough lexical support, allow demotion for obvious non-effect.
    if llm_priority == "A" and old_p in {"B", "C"} and mg >= max(2, len(groups) - 1):
        new_p = "A"
    elif llm_priority == "C" and old_p == "A":
        new_p = "B"
    elif llm_priority == "C" and old_p == "B":
        new_p = "C"

    promoted = 1 if _priority_score(new_p) > _priority_score(old_p) else 0
    demoted = 1 if _priority_score(new_p) < _priority_score(old_p) else 0

    row["priority"] = new_p
    if llm_label in {
        "likely_intervention_effect",
        "uncertain_need_abstract",
        "observational_or_non_effect",
        "review_or_protocol",
    }:
        row["class_label"] = llm_label
    if llm_reason:
        base_reason = str(row.get("reason", "")).strip()
        row["reason"] = f"{base_reason}；LLM: {llm_reason}" if base_reason else f"LLM: {llm_reason}"
    if row.get("verdict") == "include_candidate":
        row["action"] = "优先纳入候选（建议全文）"
    elif row.get("verdict") == "background_only":
        row["action"] = "背景阅读（不进效应池）"
    elif row.get("verdict") == "exclude":
        row["action"] = "排除（不纳入）"
    return True, promoted, demoted


def _apply_llm_semantic_triage(
    rows: List[Dict[str, Any]],
    groups: List[List[str]],
    max_rows: int,
    context_text: str = "",
    triage_timeout_sec: Optional[int] = None,
) -> Dict[str, Any]:
    if (not settings.feature_llm_triage_enabled) or max_rows <= 0 or (not settings.openai_api_key):
        return {
            "enabled": False,
            "required": 0,
            "triaged": 0,
            "promoted": 0,
            "demoted": 0,
            "cached_hits": 0,
            "batches": 0,
            "failed_batches": 0,
            "incomplete": False,
            "error": "",
        }
    if not rows:
        return {
            "enabled": True,
            "required": 0,
            "triaged": 0,
            "promoted": 0,
            "demoted": 0,
            "cached_hits": 0,
            "batches": 0,
            "failed_batches": 0,
            "incomplete": False,
            "error": "",
        }

    target_rows = rows[: max_rows]
    row_by_id = {_record_id(r): r for r in target_rows}
    eval_rows: List[Dict[str, Any]] = []
    by_cache_key: Dict[str, Dict[str, Any]] = {}
    for row in target_rows:
        eval_row = {
            "id": _record_id(row),
            "title": str(row.get("title", "")).strip(),
            "year": str(row.get("year", "")).strip(),
            "journal": str(row.get("journal", "")).strip(),
            "match_groups": _int_or(row.get("match_groups"), 0),
            "abstract": str(row.get("abstract", "")).strip()[: int(settings.llm_triage_abstract_chars)],
        }
        ckey = _hash_payload(
            {
                "triage_v": 2,
                "groups": groups,
                "context": (context_text or "").strip()[:400],
                "row": eval_row,
            }
        )
        eval_row["cache_key"] = ckey
        eval_rows.append(eval_row)
        by_cache_key[ckey] = eval_row

    triaged = 0
    promoted = 0
    demoted = 0
    cached_hits = 0
    missing_rows: List[Dict[str, Any]] = []

    for er in eval_rows:
        ckey = str(er.get("cache_key", "")).strip()
        cached = _cache_get(LLM_TRIAGE_CACHE_PATH, ckey)
        if not cached:
            missing_rows.append(er)
            continue
        row = row_by_id.get(str(er.get("id", "")).strip())
        if not row:
            continue
        applied, p, d = _apply_triage_item_to_row(row, cached, groups)
        if applied:
            triaged += 1
            promoted += p
            demoted += d
            cached_hits += 1
        else:
            missing_rows.append(er)

    failed_batches = 0
    errors: List[str] = []
    batches: List[List[Dict[str, Any]]] = []
    bsz = int(settings.llm_triage_batch_size)
    for i in range(0, len(missing_rows), bsz):
        batches.append(missing_rows[i : i + bsz])

    if batches:
        workers = min(int(settings.llm_triage_workers), max(1, len(batches)))
        with ThreadPoolExecutor(max_workers=workers) as ex:
            fut_map = {
                ex.submit(
                    _call_llm_triage_batch,
                    groups=groups,
                    context_text=context_text,
                    timeout_sec=triage_timeout_sec,
                    batch_rows=[
                        {
                            "id": r.get("id", ""),
                            "title": r.get("title", ""),
                            "year": r.get("year", ""),
                            "journal": r.get("journal", ""),
                            "match_groups": r.get("match_groups", 0),
                            "abstract": r.get("abstract", ""),
                        }
                        for r in batch
                    ],
                ): batch
                for batch in batches
            }
            for fut, batch in fut_map.items():
                try:
                    result = fut.result()
                except Exception as e:
                    failed_batches += 1
                    errors.append(str(e))
                    continue
                if not result.get("ok"):
                    failed_batches += 1
                    errors.append(str(result.get("error", "llm_batch_failed")))
                    continue
                items_by_id = result.get("items_by_id", {})
                if not isinstance(items_by_id, dict):
                    failed_batches += 1
                    errors.append("invalid_llm_items")
                    continue
                for er in batch:
                    rid = str(er.get("id", "")).strip()
                    it = items_by_id.get(rid, {})
                    if not isinstance(it, dict) or not it:
                        continue
                    row = row_by_id.get(rid)
                    if not row:
                        continue
                    applied, p, d = _apply_triage_item_to_row(row, it, groups)
                    if not applied:
                        continue
                    triaged += 1
                    promoted += p
                    demoted += d
                    _cache_set(
                        LLM_TRIAGE_CACHE_PATH,
                        str(er.get("cache_key", "")).strip(),
                        {
                            "label": str(it.get("label", "")).strip(),
                            "priority": str(it.get("priority", "")).strip().upper(),
                            "reason": str(it.get("reason", "")).strip(),
                            "reason_cn": str(it.get("reason_cn", "")).strip(),
                            "title_zh": str(it.get("title_zh", "")).strip(),
                            "abstract_zh": str(it.get("abstract_zh", "")).strip(),
                            "verdict": str(it.get("verdict", "")).strip().lower(),
                            "confidence": str(it.get("confidence", "")).strip().lower(),
                            "updated_at": datetime.now().isoformat(),
                        },
                    )

    required = len(target_rows)
    incomplete = triaged < required
    err_text = ""
    if errors:
        err_text = "; ".join(errors[:3])
        if len(errors) > 3:
            err_text += f" ... (+{len(errors) - 3} more)"

    return {
        "enabled": True,
        "required": required,
        "triaged": triaged,
        "promoted": promoted,
        "demoted": demoted,
        "cached_hits": cached_hits,
        "batches": len(batches),
        "failed_batches": failed_batches,
        "incomplete": incomplete,
        "error": err_text,
    }


def _fetch_abstract_from_europepmc(pmid: str = "", doi: str = "") -> Tuple[str, str]:
    base = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
    headers = {"User-Agent": "MetaFeasibilityAgentV2-StandardEvidence"}
    queries: List[str] = []
    if pmid:
        queries.append(f"EXT_ID:{pmid} AND SRC:MED")
    if doi:
        queries.append(f'DOI:"{doi}"')

    for q in queries:
        try:
            r = requests.get(
                base,
                params={
                    "query": q,
                    "resultType": "core",
                    "format": "json",
                    "pageSize": 1,
                },
                headers=headers,
                timeout=25,
            )
            r.raise_for_status()
            data = r.json()
            rows = (data.get("resultList") or {}).get("result", []) or []
            if not rows:
                continue
            abs_text = str(rows[0].get("abstractText", "")).strip()
            if abs_text:
                return _strip_html(abs_text), "europepmc"
        except Exception:
            continue
    return "", ""


def _fetch_abstracts_for_rows(rows: List[Dict[str, Any]], max_workers: int = 6) -> None:
    if not rows:
        return

    miss_rows: List[Dict[str, Any]] = []
    for row in rows:
        rid = _record_id(row)
        cached = _cache_get(ABSTRACT_CACHE_PATH, rid)
        cached_abs = str(cached.get("abstract", "")).strip()
        if cached_abs:
            row["abstract"] = cached_abs
            row["abstract_source"] = str(cached.get("source", "cache")).strip() or "cache"
        else:
            miss_rows.append(row)

    if not miss_rows:
        return

    def _task(row: Dict[str, Any]) -> Tuple[str, str, str]:
        pmid = str(row.get("pmid", "")).strip()
        doi = str(row.get("doi", "")).strip().lower()
        abs_text, src = _fetch_abstract_from_europepmc(pmid=pmid, doi=doi)
        return _record_id(row), abs_text, src

    row_by_id = {_record_id(r): r for r in miss_rows}
    with ThreadPoolExecutor(max_workers=max(2, min(max_workers, 12))) as ex:
        futs = [ex.submit(_task, r) for r in miss_rows]
        for fut in as_completed(futs):
            try:
                rid, abs_text, src = fut.result()
            except Exception:
                continue
            row = row_by_id.get(rid)
            if not row:
                continue
            row["abstract"] = abs_text
            row["abstract_source"] = src
            if abs_text:
                _cache_set(
                    ABSTRACT_CACHE_PATH,
                    rid,
                    {
                        "abstract": abs_text,
                        "source": src or "europepmc",
                        "updated_at": datetime.now().isoformat(),
                    },
                )


def _build_semantic_query_text(groups: List[List[str]], context_text: str) -> str:
    ctx = (context_text or "").strip()
    if ctx:
        return ctx[:1200]
    parts: List[str] = []
    for g in groups[:6]:
        if not isinstance(g, list):
            continue
        terms = [str(x).strip() for x in g[:4] if str(x).strip()]
        if terms:
            parts.append(" / ".join(terms))
    return "; ".join(parts)[:1200]


def _build_semantic_doc_text(row: Dict[str, Any]) -> str:
    title = str(row.get("title", "")).strip()
    journal = str(row.get("journal", "")).strip()
    abstract = str(row.get("abstract", "")).strip()
    parts = [p for p in [title, journal, abstract] if p]
    text = "\n".join(parts).strip()
    if not text:
        return ""
    return text[: int(settings.semantic_text_max_chars)]


def _apply_semantic_retrieval(
    rows: List[Dict[str, Any]],
    *,
    groups: List[List[str]],
    context_text: str,
) -> Dict[str, Any]:
    if not rows:
        return {"enabled": False, "error": "", "scores": {}, "indexed": 0}

    query_text = _build_semantic_query_text(groups, context_text)
    collection = f"deep_probe_{_hash_payload({'groups': groups, 'ctx': query_text[:300]})[:16]}"

    documents: List[Dict[str, Any]] = []
    for row in rows:
        rid = _record_id(row)
        text = _build_semantic_doc_text(row)
        if not rid or not text:
            continue
        documents.append(
            {
                "id": rid,
                "text": text,
                "meta": {
                    "year": str(row.get("year", "")).strip(),
                    "match_groups": _int_or(row.get("match_groups"), 0),
                },
            }
        )

    try:
        summary = semantic_rank_documents(
            collection=collection,
            query_text=query_text,
            documents=documents,
        )
    except Exception as e:
        summary = {"enabled": True, "error": str(e), "scores": {}, "indexed": len(documents)}
    scores = summary.get("scores", {}) if isinstance(summary, dict) else {}
    if not isinstance(scores, dict):
        scores = {}

    ranked_ids = sorted(
        scores.items(),
        key=lambda kv: float((kv[1] or {}).get("final_score", 0.0) or 0.0),
        reverse=True,
    )
    rank_by_id = {doc_id: idx + 1 for idx, (doc_id, _s) in enumerate(ranked_ids)}

    for row in rows:
        rid = _record_id(row)
        sc = scores.get(rid, {}) if isinstance(scores, dict) else {}
        row["semantic_recall_score"] = float(sc.get("recall_score", 0.0) or 0.0)
        row["semantic_rerank_score"] = float(sc.get("rerank_score", 0.0) or 0.0)
        row["semantic_final_score"] = float(sc.get("final_score", row["semantic_recall_score"]) or 0.0)
        row["semantic_rank"] = int(rank_by_id.get(rid, len(rows) + 1))

    if isinstance(summary, dict):
        summary["collection"] = collection
        summary["query_text"] = query_text[:240]
    return summary if isinstance(summary, dict) else {"enabled": False, "error": "invalid semantic summary", "scores": {}}


def _build_evidence_pack(
    *,
    strict_csv_path: str,
    dedup_csv_path: str,
    groups: List[List[str]],
    mode_spec: ModeSpec,
    context_text: str = "",
    from_year_ref: Optional[int] = None,
    triage_timeout_sec: Optional[int] = None,
    candidate_pool_min_rows: Optional[int] = None,
    fallback_min_match_groups: Optional[int] = None,
    llm_triage_max_rows: Optional[int] = None,
    enforce_ai_hard_gate: bool = False,
    enable_ai_sort_boost: bool = False,
    enable_journal_prior: bool = False,
    enable_final_rank_blend: bool = False,
    enable_v4_verdict_rerank: bool = False,
    final_rank_semantic_weight: float = 0.52,
    final_rank_priority_weight: float = 0.20,
    final_rank_ai_weight: float = 0.14,
    final_rank_journal_weight: float = 0.08,
    final_rank_recency_weight: float = 0.06,
) -> Dict[str, Any]:
    if candidate_pool_min_rows is None:
        min_rows = max(6, int(mode_spec.priority_limit))
    else:
        try:
            min_rows = max(4, min(80, int(candidate_pool_min_rows)))
        except Exception:
            min_rows = max(6, int(mode_spec.priority_limit))
    rows, pool_meta = _select_candidate_pool_rows(
        strict_csv_path=strict_csv_path,
        dedup_csv_path=dedup_csv_path,
        group_count=len(groups),
        min_rows=min_rows,
        fallback_min_groups=fallback_min_match_groups,
    )
    if not rows:
        return {
            "ok": False,
            "error": "no candidate rows",
            "requested_n": 0,
            "scored_rows": [],
            "priority_rows": [],
            "summary": {"pool_source": pool_meta.get("pool_source", "strict"), "pool_rows": 0},
        }

    from_year_anchor = int(from_year_ref or settings.default_from_year)

    unique_rows: List[Dict[str, Any]] = []
    seen = set()
    ai_gate_blocked = 0
    journal_mapped = 0
    for r in rows:
        rid = _record_id(r)
        if rid in seen:
            continue
        seen.add(rid)
        rr: Dict[str, Any] = dict(r)
        rr.update(_classify_candidate_row(rr))
        rr["match_groups"] = _int_or(rr.get("match_groups"), 0)
        rr["source_count"] = _int_or(rr.get("source_count"), 0)
        rr["year_num"] = _int_or(rr.get("year"), 0)
        rr["abstract"] = ""
        rr["abstract_source"] = ""
        rr["llm_priority"] = ""
        rr["llm_label"] = ""
        rr["llm_reason"] = ""
        rr["title_zh"] = ""
        rr["abstract_zh"] = ""
        rr["reason_zh"] = ""
        rr["verdict"] = ""
        rr["verdict_confidence"] = ""
        rr["semantic_recall_score"] = 0.0
        rr["semantic_rerank_score"] = 0.0
        rr["semantic_final_score"] = 0.0
        rr["semantic_rank"] = len(rows) + 1
        rr["final_rank_score"] = 0.0
        rr["ai_signal"] = 1 if _row_has_ai_signal(rr, groups) else 0
        rr["ai_gate_blocked"] = 0
        rr["journal_prior_score"] = _journal_prior_score(rr) if enable_journal_prior else 0.0
        if rr["journal_prior_score"] > 0:
            journal_mapped += 1
        if enforce_ai_hard_gate and int(rr.get("ai_signal", 0) or 0) <= 0:
            if str(rr.get("class_label", "")) in {"likely_intervention_effect", "uncertain_need_abstract"}:
                rr["class_label"] = "uncertain_need_abstract"
                rr["priority"] = "C"
                rr["action"] = "背景阅读（不进效应池）"
                base_reason = str(rr.get("reason", "")).strip()
                rr["reason"] = (
                    f"{base_reason}；AI硬门未命中（标题未见AI干预信号）"
                    if base_reason
                    else "AI硬门未命中（标题未见AI干预信号）"
                )
            rr["ai_gate_blocked"] = 1
            ai_gate_blocked += 1
        unique_rows.append(rr)

    def _compute_final_rank_score(row: Dict[str, Any]) -> float:
        sem = float(row.get("semantic_final_score", row.get("semantic_recall_score", 0.0)) or 0.0)
        sem = max(0.0, min(1.0, sem))
        pri = _priority_score_norm(str(row.get("priority", "")))
        ai = 1.0 if int(row.get("ai_signal", 0) or 0) > 0 else 0.0
        journal = float(row.get("journal_prior_score", 0.0) or 0.0)
        if not enable_journal_prior:
            journal = 0.0
        recency = _year_recency_norm(_int_or(row.get("year_num"), 0), from_year_anchor)

        w_sem = max(0.0, float(final_rank_semantic_weight))
        w_pri = max(0.0, float(final_rank_priority_weight))
        w_ai = max(0.0, float(final_rank_ai_weight)) if enable_ai_sort_boost else 0.0
        w_journal = max(0.0, float(final_rank_journal_weight)) if enable_journal_prior else 0.0
        w_recency = max(0.0, float(final_rank_recency_weight))
        total = w_sem + w_pri + w_ai + w_journal + w_recency
        if total <= 0.0:
            w_sem, w_pri, w_ai, w_journal, w_recency, total = 1.0, 0.0, 0.0, 0.0, 0.0, 1.0

        score = (
            sem * w_sem
            + pri * w_pri
            + ai * w_ai
            + journal * w_journal
            + recency * w_recency
        ) / total
        return max(0.0, min(1.0, float(score)))

    def _sort_rows(*, include_semantic: bool) -> None:
        if enable_final_rank_blend:
            for row in unique_rows:
                row["final_rank_score"] = round(_compute_final_rank_score(row), 6)
            unique_rows.sort(
                key=lambda x: (
                    float(x.get("final_rank_score", 0.0) or 0.0),
                    float(x.get("semantic_final_score", 0.0) or 0.0) if include_semantic else 0.0,
                    _priority_score(str(x.get("priority", ""))),
                    float(x.get("journal_prior_score", 0.0) or 0.0) if enable_journal_prior else 0.0,
                    _int_or(x.get("match_groups"), 0),
                    _int_or(x.get("source_count"), 0),
                    _int_or(x.get("year_num"), 0),
                ),
                reverse=True,
            )
            return

        for row in unique_rows:
            row["final_rank_score"] = 0.0
        if include_semantic:
            unique_rows.sort(
                key=lambda x: (
                    int(x.get("ai_signal", 0) or 0) if enable_ai_sort_boost else 0,
                    _priority_score(str(x.get("priority", ""))),
                    float(x.get("semantic_final_score", 0.0) or 0.0),
                    float(x.get("journal_prior_score", 0.0) or 0.0) if enable_journal_prior else 0.0,
                    _int_or(x.get("match_groups"), 0),
                    _int_or(x.get("source_count"), 0),
                    _int_or(x.get("year_num"), 0),
                ),
                reverse=True,
            )
        else:
            unique_rows.sort(
                key=lambda x: (
                    int(x.get("ai_signal", 0) or 0) if enable_ai_sort_boost else 0,
                    _priority_score(str(x.get("priority", ""))),
                    _int_or(x.get("match_groups"), 0),
                    _int_or(x.get("source_count"), 0),
                    _int_or(x.get("year_num"), 0),
                    float(x.get("journal_prior_score", 0.0) or 0.0) if enable_journal_prior else 0.0,
                ),
                reverse=True,
            )

    _sort_rows(include_semantic=False)

    mode_norm = mode_spec.id
    requested_n = min(max(0, int(mode_spec.abstract_limit)), len(unique_rows))
    abstract_rows = [dict(r) for r in unique_rows[:requested_n]]
    if requested_n > 0:
        _fetch_abstracts_for_rows(abstract_rows, max_workers=8 if mode_norm == "deep" else 6)
        abs_map = {_record_id(r): r for r in abstract_rows}
        for i, r in enumerate(unique_rows):
            rid = _record_id(r)
            if rid in abs_map:
                unique_rows[i]["abstract"] = abs_map[rid].get("abstract", "")
                unique_rows[i]["abstract_source"] = abs_map[rid].get("abstract_source", "")

    semantic_summary = _apply_semantic_retrieval(
        unique_rows,
        groups=groups,
        context_text=context_text,
    )

    _sort_rows(include_semantic=True)

    if llm_triage_max_rows is None:
        llm_max_rows = int(settings.llm_triage_max_rows)
    else:
        try:
            llm_max_rows = max(0, min(120, int(llm_triage_max_rows)))
        except Exception:
            llm_max_rows = int(settings.llm_triage_max_rows)

    llm_summary = _apply_llm_semantic_triage(
        unique_rows,
        groups=groups,
        max_rows=min(len(unique_rows), llm_max_rows),
        context_text=context_text,
        triage_timeout_sec=triage_timeout_sec,
    )

    _sort_rows(include_semantic=True)

    counts = {
        "likely_intervention_effect": 0,
        "uncertain_need_abstract": 0,
        "observational_or_non_effect": 0,
        "review_or_protocol": 0,
    }
    for r in unique_rows:
        cl = str(r.get("class_label", ""))
        if cl in counts:
            counts[cl] += 1
        if int(r.get("ai_gate_blocked", 0) or 0) > 0:
            r["verdict"] = "background_only"
            r["verdict_confidence"] = "high"
            r["action"] = "背景阅读（不进效应池）"
        if not str(r.get("verdict", "")).strip():
            if cl == "likely_intervention_effect":
                r["verdict"] = "include_candidate"
            elif cl == "review_or_protocol":
                r["verdict"] = "exclude"
            elif cl == "observational_or_non_effect":
                r["verdict"] = "background_only"
            else:
                r["verdict"] = "background_only" if str(r.get("priority", "")).upper() == "B" else "include_candidate"
        if not str(r.get("verdict_confidence", "")).strip():
            r["verdict_confidence"] = "medium"
        if not str(r.get("reason_zh", "")).strip():
            cl = str(r.get("class_label", "")).strip()
            if cl == "likely_intervention_effect":
                r["reason_zh"] = "标题与研究类型显示为干预效果方向，优先作为可纳入候选。"
            elif cl == "review_or_protocol":
                r["reason_zh"] = "更像综述/方案文，通常不进入效应合并。"
            elif cl == "observational_or_non_effect":
                r["reason_zh"] = "更偏观察或机制研究，建议做背景阅读，不纳入效应池。"
            else:
                r["reason_zh"] = "当前证据处于边缘，系统先按背景阅读处理，后续若见明确干预+对照再升级。"
        if not str(r.get("title_zh", "")).strip():
            base_title = str(r.get("title", "")).strip()
            r["title_zh"] = f"（英文题名）{base_title}" if base_title else "（题名缺失）"
        if not str(r.get("abstract_zh", "")).strip():
            base_reason_zh = str(r.get("reason_zh", "")).strip()
            r["abstract_zh"] = f"中文摘要暂缺。系统判断：{base_reason_zh}" if base_reason_zh else "中文摘要暂缺。"

    if enable_v4_verdict_rerank:
        unique_rows.sort(
            key=lambda x: (
                _verdict_bucket(str(x.get("verdict", ""))),
                _class_bucket(str(x.get("class_label", ""))),
                float(x.get("final_rank_score", 0.0) or 0.0)
                if enable_final_rank_blend
                else float(x.get("semantic_final_score", 0.0) or 0.0),
                float(x.get("semantic_final_score", 0.0) or 0.0),
                _priority_score(str(x.get("priority", ""))),
                float(x.get("journal_prior_score", 0.0) or 0.0) if enable_journal_prior else 0.0,
                _int_or(x.get("year_num"), 0),
            ),
            reverse=True,
        )

    priority_rows: List[Dict[str, Any]] = []
    for r in unique_rows:
        if r.get("priority") in {"A", "B"}:
            priority_rows.append(r)
        if len(priority_rows) >= max(1, int(mode_spec.priority_limit)):
            break

    abstracts_fetched = sum(1 for r in unique_rows[:requested_n] if str(r.get("abstract", "")).strip())
    return {
        "ok": True,
        "requested_n": requested_n,
        "scored_rows": unique_rows,
        "priority_rows": priority_rows,
        "summary": {
            "candidate_unique_rows": len(unique_rows),
            "strict_unique_rows": len(unique_rows),  # backward-compatible alias
            "class_counts": counts,
            "abstracts_requested": requested_n,
            "abstracts_fetched": abstracts_fetched,
            "pool_source": pool_meta.get("pool_source", "strict"),
            "pool_threshold": pool_meta.get("pool_threshold", len(groups)),
            "pool_rows": pool_meta.get("pool_rows", len(rows)),
            "candidate_pool_min_rows": min_rows,
            "llm_triage_max_rows": llm_max_rows,
            "llm_triage": llm_summary,
            "semantic_retrieval": semantic_summary,
            "ai_hard_gate_enabled": bool(enforce_ai_hard_gate),
            "ai_sort_boost_enabled": bool(enable_ai_sort_boost),
            "journal_prior_enabled": bool(enable_journal_prior),
            "final_rank_blend_enabled": bool(enable_final_rank_blend),
            "v4_verdict_rerank_enabled": bool(enable_v4_verdict_rerank),
            "final_rank_weights": {
                "semantic": float(final_rank_semantic_weight),
                "priority": float(final_rank_priority_weight),
                "ai_signal": float(final_rank_ai_weight),
                "journal_prior": float(final_rank_journal_weight),
                "recency": float(final_rank_recency_weight),
            },
            "ai_signal_rows": sum(1 for r in unique_rows if int(r.get("ai_signal", 0) or 0) > 0),
            "ai_gate_blocked_rows": int(ai_gate_blocked),
            "journal_mapped_rows": int(journal_mapped),
        },
    }


def _write_evidence_pack_artifacts(
    run_slug: str,
    ts: str,
    mode: str,
    pack: Dict[str, Any],
) -> Dict[str, str]:
    if not pack.get("ok"):
        return {}
    scored_rows = pack.get("scored_rows", []) if isinstance(pack, dict) else []
    if not isinstance(scored_rows, list):
        return {}

    csv_path = OUTPUTS_DIR / f"deep_{run_slug}_{ts}_{mode}_priority_reading.csv"
    md_path = OUTPUTS_DIR / f"deep_{run_slug}_{ts}_{mode}_priority_reading.md"

    fields = [
        "priority",
        "class_label",
        "verdict",
        "verdict_confidence",
        "action",
        "reason",
        "reason_zh",
        "llm_priority",
        "llm_label",
        "llm_reason",
        "title",
        "title_zh",
        "year",
        "journal",
        "pmid",
        "doi",
        "url",
        "match_groups",
        "source_count",
        "semantic_recall_score",
        "semantic_rerank_score",
        "semantic_final_score",
        "semantic_rank",
        "final_rank_score",
        "ai_signal",
        "ai_gate_blocked",
        "journal_prior_score",
        "abstract_source",
        "abstract_zh",
        "abstract",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in scored_rows[: max(30, min(120, len(scored_rows)))]:
            out = {k: row.get(k, "") for k in fields}
            w.writerow(out)

    lines = []
    lines.append(f"# Priority Reading List ({mode})")
    lines.append("")
    lines.append(f"- Generated at: {datetime.now().isoformat()}")
    lines.append(f"- candidate_unique_rows: {pack.get('summary', {}).get('candidate_unique_rows', 0)}")
    lines.append(f"- abstracts_fetched: {pack.get('summary', {}).get('abstracts_fetched', 0)}")
    pool_source = str((pack.get("summary", {}) or {}).get("pool_source", "strict"))
    pool_rows = int((pack.get("summary", {}) or {}).get("pool_rows", 0) or 0)
    llm_summary = (pack.get("summary", {}) or {}).get("llm_triage", {}) or {}
    sem_summary = (pack.get("summary", {}) or {}).get("semantic_retrieval", {}) or {}
    rank_blend = bool((pack.get("summary", {}) or {}).get("final_rank_blend_enabled", False))
    verdict_rerank = bool((pack.get("summary", {}) or {}).get("v4_verdict_rerank_enabled", False))
    rank_weights = (pack.get("summary", {}) or {}).get("final_rank_weights", {}) or {}
    lines.append(f"- candidate_pool: {pool_source} ({pool_rows})")
    if llm_summary.get("enabled"):
        lines.append(
            f"- llm_triage: triaged={llm_summary.get('triaged', 0)}/{llm_summary.get('required', 0)}, cached={llm_summary.get('cached_hits', 0)}, promoted={llm_summary.get('promoted', 0)}, demoted={llm_summary.get('demoted', 0)}, batches={llm_summary.get('batches', 0)}, failed_batches={llm_summary.get('failed_batches', 0)}"
        )
    if llm_summary.get("incomplete"):
        lines.append("- llm_triage_quality_lock: incomplete triage; result should be treated as non-final")
    if llm_summary.get("error"):
        lines.append(f"- llm_triage_error: {llm_summary.get('error', '')}")
    if sem_summary.get("enabled"):
        lines.append(
            f"- semantic_retrieval: indexed={sem_summary.get('indexed', 0)}, embedded_new={sem_summary.get('embedded_new', 0)}, reused={sem_summary.get('embedded_reused', 0)}, recall_top_k={sem_summary.get('recall_top_k', 0)}, rerank_candidates={sem_summary.get('rerank_candidates', 0)}, rerank_top_n={sem_summary.get('rerank_top_n', 0)}, embed_model={sem_summary.get('embedding_model', '')}, rerank_model={sem_summary.get('rerank_model', '')}"
        )
    if sem_summary.get("error"):
        lines.append(f"- semantic_retrieval_error: {sem_summary.get('error', '')}")
    if rank_blend:
        lines.append(
            f"- final_rank_blend: semantic={rank_weights.get('semantic', 0)}, priority={rank_weights.get('priority', 0)}, ai_signal={rank_weights.get('ai_signal', 0)}, journal_prior={rank_weights.get('journal_prior', 0)}, recency={rank_weights.get('recency', 0)}"
        )
    if verdict_rerank:
        lines.append("- v4_verdict_rerank: enabled (include/background/exclude aware final ordering)")
    lines.append("")
    lines.append("## Top Priority")
    for i, row in enumerate(pack.get("priority_rows", [])[:20], 1):
        title = str(row.get("title", "")).strip()
        year = str(row.get("year", "")).strip()
        journal = str(row.get("journal", "")).strip()
        action = str(row.get("action", "")).strip()
        reason = str(row.get("reason", "")).strip()
        url = str(row.get("url", "")).strip()
        abs_text = str(row.get("abstract", "")).strip()
        if len(abs_text) > 300:
            abs_text = abs_text[:300] + "..."
        lines.append(f"{i}. {title} ({year}, {journal})")
        lines.append(f"   - 建议动作：{action}")
        lines.append(f"   - 判定理由：{reason}")
        lines.append(f"   - 链接：{url}")
        lines.append(f"   - 摘要摘录：{abs_text if abs_text else '未抓到摘要'}")
    md_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

    return {
        "priority_csv": str(csv_path.relative_to(REPO_ROOT)),
        "priority_md": str(md_path.relative_to(REPO_ROOT)),
    }


def _build_priority_preview(pack: Dict[str, Any], limit: int = 20) -> List[Dict[str, Any]]:
    rows = pack.get("priority_rows", []) if isinstance(pack, dict) else []
    if not isinstance(rows, list):
        return []
    out: List[Dict[str, Any]] = []
    for row in rows[: max(1, min(limit, 50))]:
        out.append(
            {
                "priority": str(row.get("priority", "")).strip(),
                "class_label": str(row.get("class_label", "")).strip(),
                "verdict": str(row.get("verdict", "")).strip(),
                "verdict_confidence": str(row.get("verdict_confidence", "")).strip(),
                "action": str(row.get("action", "")).strip(),
                "reason": str(row.get("reason", "")).strip(),
                "reason_zh": str(row.get("reason_zh", "")).strip(),
                "llm_priority": str(row.get("llm_priority", "")).strip(),
                "llm_label": str(row.get("llm_label", "")).strip(),
                "llm_reason": str(row.get("llm_reason", "")).strip(),
                "title": str(row.get("title", "")).strip(),
                "title_zh": str(row.get("title_zh", "")).strip(),
                "year": str(row.get("year", "")).strip(),
                "journal": str(row.get("journal", "")).strip(),
                "pmid": str(row.get("pmid", "")).strip(),
                "doi": str(row.get("doi", "")).strip(),
                "url": str(row.get("url", "")).strip(),
                "semantic_recall_score": float(row.get("semantic_recall_score", 0.0) or 0.0),
                "semantic_rerank_score": float(row.get("semantic_rerank_score", 0.0) or 0.0),
                "semantic_final_score": float(row.get("semantic_final_score", 0.0) or 0.0),
                "semantic_rank": int(row.get("semantic_rank", 0) or 0),
                "final_rank_score": float(row.get("final_rank_score", 0.0) or 0.0),
                "ai_signal": int(row.get("ai_signal", 0) or 0),
                "ai_gate_blocked": int(row.get("ai_gate_blocked", 0) or 0),
                "journal_prior_score": float(row.get("journal_prior_score", 0.0) or 0.0),
                "abstract_zh": str(row.get("abstract_zh", "")).strip(),
                "abstract": str(row.get("abstract", "")).strip(),
            }
        )
    return out


def _denoise_candidate_rows(
    rows: List[Dict[str, Any]],
    *,
    drop_review_protocol: bool = True,
    drop_non_effect_design: bool = True,
) -> Dict[str, Any]:
    noise_rules: Dict[str, Any] = {}
    if drop_review_protocol:
        noise_rules["protocol_or_registration"] = re.compile(r"\b(protocol|registered|registration)\b", re.I)
        noise_rules["review_or_meta"] = re.compile(r"\b(systematic review|meta[- ]analys\w*|review)\b", re.I)
    if drop_non_effect_design:
        noise_rules["non_effect_design"] = re.compile(r"\b(scoping|bibliometric|editorial|commentary|letter)\b", re.I)

    total = 0
    kept = 0
    reasons = {k: 0 for k in noise_rules.keys()}
    preview_kept: List[Dict[str, str]] = []
    seen_keys = set()

    for row in rows:
        title = str(row.get("title", "")).strip()
        journal = str(row.get("journal", "")).strip()
        doi = str(row.get("doi", "")).strip().lower()
        pmid = str(row.get("pmid", "")).strip()
        if doi:
            rid = f"doi:{doi}"
        elif pmid:
            rid = f"pmid:{pmid}"
        else:
            rid = f"title:{_norm_title(title)}"
        if rid in seen_keys:
            continue
        seen_keys.add(rid)
        total += 1
        text = title.lower()

        hit_reason = ""
        for reason, pat in noise_rules.items():
            if pat.search(text):
                hit_reason = reason
                break
        if hit_reason:
            reasons[hit_reason] += 1
            continue

        kept += 1
        if len(preview_kept) < 10:
            preview_kept.append(
                {
                    "title": title,
                    "year": str(row.get("year", "")).strip(),
                    "journal": journal,
                    "url": str(row.get("url", "")).strip(),
                }
            )

    removed = max(0, total - kept)
    keep_ratio = round(kept / total, 4) if total else 0.0
    low = int(round(kept * 0.35))
    high = int(round(kept * 0.7))
    if kept > 0:
        low = max(1, low)
        high = max(low, high)

    return {
        "ok": True,
        "total": total,
        "kept": kept,
        "removed": removed,
        "keep_ratio": keep_ratio,
        "estimated_includable_low": low,
        "estimated_includable_high": high,
        "reasons": reasons,
        "preview_kept": preview_kept,
    }


def _denoise_strict_candidates(csv_path: str) -> Dict[str, Any]:
    p = _resolve_safe_path(csv_path)
    if not p.exists():
        return {
            "ok": False,
            "error": f"strict candidates file not found: {csv_path}",
            "total": 0,
            "kept": 0,
            "removed": 0,
            "keep_ratio": 0.0,
            "reasons": {},
            "preview_kept": [],
        }
    rows = _read_csv_rows(p, limit=None)
    return _denoise_candidate_rows(rows)


def _meta_overlap_probe(groups: List[List[str]], max_results: int = 8) -> Dict[str, Any]:
    seed = " ".join([g[0] for g in groups[:4]])
    query = f"{seed} meta-analysis systematic review randomized trial"
    res = web_search(query=query, max_results=max_results)
    if not res.get("ok"):
        return {
            "ok": False,
            "query": query,
            "errors": res.get("errors", []),
            "meta_like_results": [],
        }

    meta_like: List[Dict[str, str]] = []
    for row in res.get("results", []):
        title = str(row.get("title", "")).strip()
        snippet = str(row.get("snippet", "")).strip()
        text = f"{title} {snippet}".lower()
        if not re.search(r"\b(meta[- ]analysis|systematic review|review)\b", text):
            continue
        yr = ""
        ym = re.search(r"\b(20\d{2})\b", text)
        if ym:
            yr = ym.group(1)
        meta_like.append(
            {
                "title": title,
                "url": str(row.get("url", "")).strip(),
                "snippet": snippet,
                "year_hint": yr,
                "source": str(row.get("source", "")).strip(),
            }
        )
        if len(meta_like) >= max_results:
            break

    return {
        "ok": True,
        "query": query,
        "meta_like_results": meta_like,
        "errors": res.get("errors", []),
    }


def _summarize_source_errors(errors: Dict[str, Any]) -> str:
    if not isinstance(errors, dict) or not errors:
        return "无明显错误"
    brief: List[str] = []
    for src, raw in errors.items():
        msg = str(raw or "").strip()
        low = msg.lower()
        if "429" in msg:
            brief.append(f"{src}: 429 限流")
            continue
        if "timeout" in low or "timed out" in low:
            brief.append(f"{src}: 超时")
            continue
        if "connection" in low:
            brief.append(f"{src}: 连接失败")
            continue
        short = msg
        if " err=" in short:
            short = short.split(" err=", 1)[-1]
        short = short[:80].strip()
        brief.append(f"{src}: {short if short else '失败'}")
    return "；".join(brief[:4])


def _decide_deep(
    selected_metrics: Dict[str, Any],
    denoise: Dict[str, Any],
    evidence_pack_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    pub = selected_metrics.get("pubmed", {}) if isinstance(selected_metrics, dict) else {}
    epm = selected_metrics.get("europepmc", {}) if isinstance(selected_metrics, dict) else {}
    strict = int(selected_metrics.get("strict_count", 0) or 0)

    def _num(v: Any) -> int:
        try:
            return int(v)
        except Exception:
            return -1

    evidence = max(_num(pub.get("intervention")), _num(epm.get("intervention")))
    competition = max(_num(pub.get("meta")), _num(epm.get("meta")))
    kept = int(denoise.get("kept", 0) or 0)
    strict = int(selected_metrics.get("strict_count", 0) or 0)
    medium_plus = int(selected_metrics.get("medium_plus_count", 0) or 0)
    pool_rows = int(denoise.get("candidate_pool_rows", strict) or strict)
    fallback_focus = medium_plus if medium_plus > 0 else int(round(pool_rows * 0.35))
    focus_proxy = strict if strict > 0 else fallback_focus
    pool_source = str(denoise.get("candidate_pool_source", "strict"))

    reasons = [
        f"intervention_proxy={evidence}",
        f"meta_overlap_proxy={competition}",
        f"strict_candidates={strict}",
        f"medium_plus_candidates={medium_plus}",
        f"candidate_pool_rows={pool_rows}",
        f"focus_proxy={focus_proxy}",
        f"denoised_candidates={kept}",
        f"candidate_pool_source={pool_source}",
    ]

    llm_summary = evidence_pack_summary if isinstance(evidence_pack_summary, dict) else {}
    triage = llm_summary.get("llm_triage", {}) if isinstance(llm_summary, dict) else {}
    triage_required = int(triage.get("required", 0) or 0)
    triage_done = int(triage.get("triaged", 0) or 0)
    triage_enabled = bool(triage.get("enabled", False))
    triage_incomplete = triage_enabled and triage_required > 0 and triage_done < triage_required

    if settings.feature_quality_lock_enabled and settings.feature_llm_triage_enabled and triage_incomplete:
        reasons.append(
            f"quality_lock_hold: llm_triage_incomplete ({triage_done}/{triage_required})"
        )
        if triage.get("error"):
            reasons.append(f"llm_triage_error={triage.get('error', '')}")
        return {"label": "Pending-LLM", "is_final": False, "reasons": reasons}

    if evidence < 6 and kept < 5 and focus_proxy < 8 and medium_plus < 12:
        label = "No-Go"
        reasons.append("evidence too sparse after denoise")
    elif evidence >= 25 and kept < 5 and focus_proxy >= 10:
        label = "Revise-Go"
        reasons.append("retrieval likely over-tightened; broaden inclusion wording")
    elif competition >= 12 and kept < 12:
        label = "Revise-Go"
        reasons.append("competition visible; require sharper PICO")
    elif focus_proxy >= 18 and kept >= 10 and evidence >= 12:
        label = "Go"
        reasons.append("evidence volume supports meta feasibility")
    else:
        label = "Revise-Go"
        reasons.append("feasible but topic scope needs tightening")
    return {"label": label, "is_final": True, "reasons": reasons}


def _build_detailed_report(
    *,
    topic_text: str,
    groups: List[List[str]],
    from_year: int,
    top_n: int,
    baseline: Dict[str, Any],
    tightened: Dict[str, Any],
    selected: Dict[str, Any],
    denoise: Dict[str, Any],
    overlap: Dict[str, Any],
    decision: Dict[str, Any],
    selected_mode: str,
    analysis_mode: str,
    evidence_pack: Dict[str, Any],
    evidence_files: Dict[str, str],
    report_path: Path,
) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    b_metrics = baseline.get("metrics", {}) if isinstance(baseline, dict) else {}
    t_metrics = tightened.get("metrics", {}) if isinstance(tightened, dict) else {}
    s_metrics = selected.get("metrics", {}) if isinstance(selected, dict) else {}

    def _db_counts(m: Dict[str, Any], name: str) -> Dict[str, str]:
        d = m.get(name, {}) if isinstance(m, dict) else {}
        return {
            "broad": _fmt_count(d.get("broad")),
            "meta": _fmt_count(d.get("meta")),
            "intervention": _fmt_count(d.get("intervention")),
        }

    b_pub, b_epm = _db_counts(b_metrics, "pubmed"), _db_counts(b_metrics, "europepmc")
    t_pub, t_epm = _db_counts(t_metrics, "pubmed"), _db_counts(t_metrics, "europepmc")
    s_pub, s_epm = _db_counts(s_metrics, "pubmed"), _db_counts(s_metrics, "europepmc")

    b_strict = int(b_metrics.get("strict_count", 0) or 0)
    t_strict = int(t_metrics.get("strict_count", 0) or 0)
    s_strict = int(s_metrics.get("strict_count", 0) or 0)
    b_medium = int(b_metrics.get("medium_plus_count", 0) or 0)
    t_medium = int(t_metrics.get("medium_plus_count", 0) or 0)
    s_medium = int(s_metrics.get("medium_plus_count", 0) or 0)
    b_strict_ratio = float(b_metrics.get("strict_ratio", 0.0) or 0.0)
    t_strict_ratio = float(t_metrics.get("strict_ratio", 0.0) or 0.0)
    s_strict_ratio = float(s_metrics.get("strict_ratio", 0.0) or 0.0)
    b_medium_ratio = float(b_metrics.get("medium_plus_ratio", 0.0) or 0.0)
    t_medium_ratio = float(t_metrics.get("medium_plus_ratio", 0.0) or 0.0)
    s_medium_ratio = float(s_metrics.get("medium_plus_ratio", 0.0) or 0.0)
    s_medium_threshold = int(s_metrics.get("medium_plus_threshold", max(2, len(groups) - 1)) or max(2, len(groups) - 1))
    strict_delta = t_strict - b_strict

    b_dedup = int(b_metrics.get("dedup_unique", 0) or 0)
    t_dedup = int(t_metrics.get("dedup_unique", 0) or 0)
    s_dedup = int(s_metrics.get("dedup_unique", 0) or 0)
    dedup_delta = t_dedup - b_dedup

    overlap_rows = overlap.get("meta_like_results", []) if isinstance(overlap, dict) else []
    overlap_block = []
    for row in overlap_rows[:6]:
        title = row.get("title", "").strip()
        url = row.get("url", "").strip()
        year_hint = row.get("year_hint", "").strip()
        ypart = f"（{year_hint}）" if year_hint else ""
        overlap_block.append(f"- {title}{ypart}：{url}")
    if not overlap_block:
        overlap_block.append("- 本轮补充搜索未返回明确 Meta 条目（或检索源限流）。")

    source_errors = s_metrics.get("source_errors", {}) if isinstance(s_metrics, dict) else {}
    err_line = _summarize_source_errors(source_errors)
    err_note = ""
    if isinstance(source_errors, dict) and any("429" in str(v) for v in source_errors.values()):
        err_note = "（限流源已降级处理，核心判断仍以 PubMed/EuropePMC 为主）"

    summary_file = selected.get("files", {}).get("summary", "")
    counts_file = selected.get("files", {}).get("counts", "")
    strict_file = selected.get("files", {}).get("strict_candidates", "")
    baseline_summary = baseline.get("files", {}).get("summary", "")
    priority_md = evidence_files.get("priority_md", "") or "未生成"
    priority_csv = evidence_files.get("priority_csv", "") or "未生成"

    label = decision.get("label", "Revise-Go")
    is_final = bool(decision.get("is_final", True))
    reason_lines = [f"- {r}" for r in decision.get("reasons", [])]
    if not reason_lines:
        reason_lines = ["- 无法生成决策原因，请复跑。"]

    denoise_reasons = denoise.get("reasons", {}) if isinstance(denoise, dict) else {}
    ev_summary = evidence_pack.get("summary", {}) if isinstance(evidence_pack, dict) else {}
    class_counts = ev_summary.get("class_counts", {}) if isinstance(ev_summary, dict) else {}
    candidate_pool_source = str(denoise.get("candidate_pool_source", ev_summary.get("pool_source", "strict")))
    candidate_pool_rows = int(denoise.get("candidate_pool_rows", ev_summary.get("pool_rows", 0)) or 0)
    candidate_pool_threshold = int(
        denoise.get("candidate_pool_threshold", ev_summary.get("pool_threshold", s_medium_threshold)) or s_medium_threshold
    )
    llm_triage = ev_summary.get("llm_triage", {}) if isinstance(ev_summary, dict) else {}
    llm_triage_enabled = bool(llm_triage.get("enabled", False))
    llm_triage_line = (
        f"triaged={llm_triage.get('triaged', 0)}/{llm_triage.get('required', 0)}, cached={llm_triage.get('cached_hits', 0)}, promoted={llm_triage.get('promoted', 0)}, demoted={llm_triage.get('demoted', 0)}, batches={llm_triage.get('batches', 0)}, failed_batches={llm_triage.get('failed_batches', 0)}"
        if llm_triage_enabled
        else "disabled"
    )
    if llm_triage.get("error"):
        llm_triage_line += f", error={llm_triage.get('error', '')}"
    semantic_summary = ev_summary.get("semantic_retrieval", {}) if isinstance(ev_summary, dict) else {}
    semantic_enabled = bool(semantic_summary.get("enabled", False))
    semantic_line = (
        f"indexed={semantic_summary.get('indexed', 0)}, embedded_new={semantic_summary.get('embedded_new', 0)}, reused={semantic_summary.get('embedded_reused', 0)}, recall_top_k={semantic_summary.get('recall_top_k', 0)}, rerank_candidates={semantic_summary.get('rerank_candidates', 0)}, rerank_top_n={semantic_summary.get('rerank_top_n', 0)}, embed_model={semantic_summary.get('embedding_model', '')}, rerank_model={semantic_summary.get('rerank_model', '')}"
        if semantic_enabled
        else "disabled"
    )
    if semantic_summary.get("error"):
        semantic_line += f", error={semantic_summary.get('error', '')}"
    quality_lock_note = "非最终（等待 LLM 复核补全）" if not is_final else "最终"
    selected_focus_proxy = s_strict if s_strict > 0 else int(round(s_medium * 0.35))
    priority_rows = evidence_pack.get("priority_rows", []) if isinstance(evidence_pack, dict) else []
    priority_lines: List[str] = []
    for i, row in enumerate(priority_rows[:8], 1):
        title = str(row.get("title", "")).strip()
        year = str(row.get("year", "")).strip()
        journal = str(row.get("journal", "")).strip()
        action = str(row.get("action", "")).strip()
        reason = str(row.get("reason", "")).strip()
        abs_text = str(row.get("abstract", "")).strip()
        if len(abs_text) > 220:
            abs_text = abs_text[:220] + "..."
        priority_lines.append(f"{i}. {title}（{year}, {journal}）")
        priority_lines.append(f"   - 动作：{action}")
        priority_lines.append(f"   - 理由：{reason}")
        priority_lines.append(f"   - 摘要摘录：{abs_text if abs_text else '未抓到摘要'}")
    if not priority_lines:
        priority_lines = ["- 本轮未形成稳定优先阅读清单（可重跑或放宽主题词）。"]

    report = f"""截至 {today}，我已完成一轮深度评估（V2 多数据库，分阶段流程）。

结论
- {label}（{quality_lock_note}）
- 这是基于“宽检索→收紧→去噪→Meta重叠”后的结论，不是单轮快查。
- 在 strict 过严时会自动回退到 medium+ 候选池，并可叠加 LLM 语义复核。
- 当前主题可行性以去噪后候选池为准，建议按 PICO 继续收窄后进入正式纳入。

指标释义（先看这个，再看数字）
- `broad`：主题广义相关文献量（范围最宽）。
- `meta`：标题/类型层面像 Meta/系统综述的数量（不是“你要做的Meta可直接纳入数”）。
- `intervention`：标题/类型层面像干预或试验研究的数量（候选池信号，不等于最终纳入）。
- `去重后候选`：多库合并后去重的唯一记录数。
- `严格匹配候选`：标题同时命中所有关键词组的记录数（偏严格）。
- `中等放宽候选`：至少命中 `N-1` 个关键词组的记录数（用于防止 strict 误杀）。
- `protocol`：被识别为“研究方案/注册稿（未出结果）”而移除的条目数。
- `review`：被识别为综述/Meta而移除的条目数（不是原始研究）。
- `non_effect_design`：社论/评论/计量等非效果评估设计而移除的条目数。

流程回放（宽检索→收紧→去噪→Meta重叠→报告）
1. 宽检索（baseline）
- PubMed broad（广义相关）：{b_pub['broad']}
- PubMed meta（Meta/系统综述线索）：{b_pub['meta']}
- PubMed intervention（干预/试验线索）：{b_pub['intervention']}
- EuropePMC broad（广义相关）：{b_epm['broad']}
- EuropePMC meta（Meta/系统综述线索）：{b_epm['meta']}
- EuropePMC intervention（干预/试验线索）：{b_epm['intervention']}
- 去重后候选：{b_dedup}
- 严格匹配候选：{b_strict}
- 中等放宽候选（>=N-1 组命中）：{b_medium}
- 严格/放宽比例：strict={b_strict_ratio:.4f}, medium+={b_medium_ratio:.4f}

2. 收紧检索（tightened）
- PubMed broad（广义相关）：{t_pub['broad']}
- PubMed meta（Meta/系统综述线索）：{t_pub['meta']}
- PubMed intervention（干预/试验线索）：{t_pub['intervention']}
- EuropePMC broad（广义相关）：{t_epm['broad']}
- EuropePMC meta（Meta/系统综述线索）：{t_epm['meta']}
- EuropePMC intervention（干预/试验线索）：{t_epm['intervention']}
- 去重后候选：{t_dedup}（相对 baseline 变化 {dedup_delta:+d}）
- 严格匹配候选：{t_strict}（相对 baseline 变化 {strict_delta:+d}）
- 中等放宽候选（>=N-1 组命中）：{t_medium}
- 严格/放宽比例：strict={t_strict_ratio:.4f}, medium+={t_medium_ratio:.4f}

3. 去噪（候选池标题级规则）
- 候选池来源：{candidate_pool_source}（阈值={candidate_pool_threshold}）
- 输入候选数：{denoise.get("total", 0)}（pool_rows={candidate_pool_rows}）
- 去噪后保留：{denoise.get("kept", 0)}
- 去噪移除：{denoise.get("removed", 0)}
- 预计最终可纳入区间：{denoise.get("estimated_includable_low", 0)} ~ {denoise.get("estimated_includable_high", 0)}
- 去噪原因统计：protocol={denoise_reasons.get("protocol_or_registration", 0)}, review={denoise_reasons.get("review_or_meta", 0)}, non_effect_design={denoise_reasons.get("non_effect_design", 0)}

4. Meta 重叠探测（web_search）
- 查询：{overlap.get("query", "")}
- 命中 Meta-like 条目：{len(overlap_rows)}
{chr(10).join(overlap_block)}

5. 数据源状态
- from_year={from_year}, top_n={top_n}
- analysis_mode={analysis_mode}
- 本轮源错误：{err_line} {err_note}

6. 候选文献深读建议（{analysis_mode}）
- 候选唯一记录：{ev_summary.get("candidate_unique_rows", ev_summary.get("strict_unique_rows", 0))}
- 候选池来源：{candidate_pool_source}（阈值={candidate_pool_threshold}, rows={candidate_pool_rows}）
- 摘要抓取：{ev_summary.get("abstracts_fetched", 0)} / {ev_summary.get("abstracts_requested", 0)}
- 语义召回+重排：{semantic_line}
- LLM 语义复核：{llm_triage_line}
- 分层统计：intervention_like={class_counts.get("likely_intervention_effect", 0)}, uncertain={class_counts.get("uncertain_need_abstract", 0)}, observational/non-effect={class_counts.get("observational_or_non_effect", 0)}, review/protocol={class_counts.get("review_or_protocol", 0)}
- AI信号命中：{ev_summary.get("ai_signal_rows", 0)} / {ev_summary.get("candidate_unique_rows", ev_summary.get("strict_unique_rows", 0))}
- AI硬门：enabled={ev_summary.get("ai_hard_gate_enabled", False)}, blocked={ev_summary.get("ai_gate_blocked_rows", 0)}
- 期刊先验：enabled={ev_summary.get("journal_prior_enabled", False)}, mapped_rows={ev_summary.get("journal_mapped_rows", 0)}
- 你可以先从以下条目读摘要（优先级从高到低）：
{chr(10).join(priority_lines)}

我查到的核心数量（最终以 tight/selected 轮为准）
- 主评估轮：{selected_mode}
- PubMed broad（广义相关）：{s_pub['broad']}
- PubMed meta（Meta/系统综述线索）：{s_pub['meta']}
- PubMed intervention（干预/试验线索）：{s_pub['intervention']}
- EuropePMC broad（广义相关）：{s_epm['broad']}
- EuropePMC meta（Meta/系统综述线索）：{s_epm['meta']}
- EuropePMC intervention（干预/试验线索）：{s_epm['intervention']}
- 去重后候选：{s_dedup}
- 严格匹配候选：{s_strict}
- 中等放宽候选（>=N-1 组命中，N-1={s_medium_threshold}）：{s_medium}
- 严格/放宽比例：strict={s_strict_ratio:.4f}, medium+={s_medium_ratio:.4f}

可行性判断（细化）
- 证据量：{ "足够" if int(denoise.get("kept", 0) or 0) >= 10 else "一般" if int(denoise.get("kept", 0) or 0) >= 5 else "不足" }
- 聚焦度：{"中高" if selected_focus_proxy >= 12 else "中" if selected_focus_proxy >= 6 else "低"}（focus_proxy={selected_focus_proxy}, strict={s_strict}, medium+={s_medium}）
- 竞争度：{"高" if max(int((s_metrics.get("pubmed", {}) or {}).get("meta", 0) or 0), int((s_metrics.get("europepmc", {}) or {}).get("meta", 0) or 0)) >= 12 else "中"}
- 综合：先按当前主题收窄 1 层后再做正式筛选，避免在高噪声池里直接提效应量。

决策依据
{chr(10).join(reason_lines)}

你现在最该怎么定题
1. 固定人群、干预、主结局三件套（PICO），不要把机制研究和干预评估混在一起。
2. 把纳入设计限制到可量化比较（优先 RCT/准实验），并提前定义效应量口径。
3. 先试跑 20 篇全文筛选，若可稳定提取再进入完整 Meta 流程。

本地结果文件
- {summary_file}
- {counts_file}
- {strict_file}
- baseline 对照：{baseline_summary}
- 优先阅读清单（csv）：{priority_csv}
- 优先阅读清单（md）：{priority_md}
- 深度报告：{report_path.relative_to(REPO_ROOT)}
    """.strip()
    return report


def _resolve_pipeline_tuning(
    *,
    tuning: Optional[Dict[str, Any]],
    group_count: int,
    mode_spec: ModeSpec,
) -> Dict[str, Any]:
    defaults = {
        "candidate_pool_min_rows": max(6, int(mode_spec.priority_limit)),
        "fallback_min_match_groups": max(2, group_count - 1),
        "drop_review_protocol": True,
        "drop_non_effect_design": True,
        "llm_triage_max_rows": int(settings.llm_triage_max_rows),
        "llm_triage_timeout_sec": int(settings.llm_triage_timeout_sec),
        "enforce_ai_hard_gate": bool(settings.feature_ai_hard_gate_enabled),
        "enable_ai_sort_boost": bool(settings.feature_ai_sort_boost_enabled),
        "enable_journal_prior": bool(settings.feature_journal_prior_enabled),
        "enable_final_rank_blend": False,
        "enable_v4_verdict_rerank": False,
        "final_rank_semantic_weight": 0.52,
        "final_rank_priority_weight": 0.20,
        "final_rank_ai_weight": 0.14,
        "final_rank_journal_weight": 0.08,
        "final_rank_recency_weight": 0.06,
    }
    if not isinstance(tuning, dict):
        return defaults

    out = dict(defaults)
    if "candidate_pool_min_rows" in tuning:
        try:
            out["candidate_pool_min_rows"] = max(4, min(80, int(tuning.get("candidate_pool_min_rows"))))
        except Exception:
            out["candidate_pool_min_rows"] = defaults["candidate_pool_min_rows"]
    if "fallback_min_match_groups" in tuning:
        try:
            val = int(tuning.get("fallback_min_match_groups"))
            out["fallback_min_match_groups"] = max(1, min(group_count, val))
        except Exception:
            out["fallback_min_match_groups"] = defaults["fallback_min_match_groups"]
    if "drop_review_protocol" in tuning:
        out["drop_review_protocol"] = bool(tuning.get("drop_review_protocol"))
    if "drop_non_effect_design" in tuning:
        out["drop_non_effect_design"] = bool(tuning.get("drop_non_effect_design"))
    if "llm_triage_max_rows" in tuning:
        try:
            out["llm_triage_max_rows"] = max(0, min(120, int(tuning.get("llm_triage_max_rows"))))
        except Exception:
            out["llm_triage_max_rows"] = defaults["llm_triage_max_rows"]
    if "llm_triage_timeout_sec" in tuning:
        try:
            out["llm_triage_timeout_sec"] = max(20, min(240, int(tuning.get("llm_triage_timeout_sec"))))
        except Exception:
            out["llm_triage_timeout_sec"] = defaults["llm_triage_timeout_sec"]
    if "enforce_ai_hard_gate" in tuning:
        out["enforce_ai_hard_gate"] = bool(tuning.get("enforce_ai_hard_gate"))
    if "enable_ai_sort_boost" in tuning:
        out["enable_ai_sort_boost"] = bool(tuning.get("enable_ai_sort_boost"))
    if "enable_journal_prior" in tuning:
        out["enable_journal_prior"] = bool(tuning.get("enable_journal_prior"))
    if "enable_final_rank_blend" in tuning:
        out["enable_final_rank_blend"] = bool(tuning.get("enable_final_rank_blend"))
    if "enable_v4_verdict_rerank" in tuning:
        out["enable_v4_verdict_rerank"] = bool(tuning.get("enable_v4_verdict_rerank"))

    def _parse_weight(name: str) -> None:
        if name not in tuning:
            return
        try:
            out[name] = max(0.0, min(2.0, float(tuning.get(name))))
        except Exception:
            out[name] = defaults[name]

    _parse_weight("final_rank_semantic_weight")
    _parse_weight("final_rank_priority_weight")
    _parse_weight("final_rank_ai_weight")
    _parse_weight("final_rank_journal_weight")
    _parse_weight("final_rank_recency_weight")
    return out


def deep_probe_topic_v2(
    topic_groups: Any = None,
    topic_text: str = "",
    from_year: Optional[int] = None,
    top_n: Optional[int] = None,
    analysis_mode: str = "standard",
    tag: Optional[str] = None,
    web_meta_max_results: int = 8,
    emit_stage: Optional[Callable[[Dict[str, Any]], None]] = None,
    max_sync_quality_retries: Optional[int] = None,
    allow_pending_result: bool = True,
    tuning: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    _ensure_output_dir()
    mode_spec = get_mode_spec(analysis_mode or settings.default_analysis_mode or "standard")
    mode = mode_spec.id
    from_year = int(from_year or settings.default_from_year)
    top_n = int(top_n or settings.default_top_n)
    top_n = max(20, min(top_n, 300))
    web_meta_max_results = max(3, min(int(web_meta_max_results), 12))

    _event(emit_stage, "输入解析", f"正在解析主题与关键词组（mode={mode}）")
    groups = _normalize_topic_groups(topic_groups) if topic_groups is not None else _topic_groups_from_text(topic_text)
    tuning_cfg = _resolve_pipeline_tuning(tuning=tuning, group_count=len(groups), mode_spec=mode_spec)
    _event(
        emit_stage,
        "输入解析",
        f"已解析 {len(groups)} 个关键词组："
        + " | ".join([f"G{i+1}={','.join(g[:3])}" for i, g in enumerate(groups)]),
        status="completed",
    )

    run_slug = slugify(tag or "_".join([g[0] for g in groups[:3]]) or "deep_probe")
    tightened_groups = _tighten_groups(groups)
    tightened: Dict[str, Any] = {"ok": False, "metrics": {}, "files": {}}

    baseline: Dict[str, Any] = {"ok": False, "metrics": {}, "files": {}}
    if mode_spec.skip_tighten:
        _event(emit_stage, "宽检索", "开始 baseline 探测（多数据库）")
        baseline = probe_topic_v2(
            topic_groups=groups,
            from_year=from_year,
            top_n=top_n,
            tag=f"deep_{run_slug}_baseline",
        )
        if not baseline.get("ok"):
            return {
                "ok": False,
                "error": "baseline probe failed",
                "baseline": baseline,
            }
        b_metrics = baseline.get("metrics", {})
        _event(
            emit_stage,
            "宽检索",
            "baseline 完成："
            f" strict={b_metrics.get('strict_count', 0)}, "
            f"dedup={b_metrics.get('dedup_unique', 0)}, "
            f"PubMed(intervention)={((b_metrics.get('pubmed') or {}).get('intervention', -1))}",
            status="completed",
        )
        _event(
            emit_stage,
            "收紧检索",
            f"{mode_spec.label} 模式跳过收紧轮，主评估直接使用 baseline",
            status="completed",
        )
        selected = baseline
        selected_mode = "baseline"
    else:
        _event(emit_stage, "宽检索", "开始 baseline 探测（多数据库，并行）")
        _event(emit_stage, "收紧检索", "开始 tightened 探测（加入干预导向约束，并行）")
        with ThreadPoolExecutor(max_workers=2) as ex:
            fut_baseline = ex.submit(
                probe_topic_v2,
                topic_groups=groups,
                from_year=from_year,
                top_n=top_n,
                tag=f"deep_{run_slug}_baseline",
            )
            fut_tightened = ex.submit(
                probe_topic_v2,
                topic_groups=tightened_groups,
                from_year=from_year,
                top_n=top_n,
                tag=f"deep_{run_slug}_tightened",
            )
            baseline = fut_baseline.result()
            tightened = fut_tightened.result()

        if not baseline.get("ok"):
            _event(emit_stage, "宽检索", "baseline 探测失败", status="failed")
            return {
                "ok": False,
                "error": "baseline probe failed",
                "baseline": baseline,
                "tightened": tightened,
            }
        b_metrics = baseline.get("metrics", {})
        _event(
            emit_stage,
            "宽检索",
            "baseline 完成："
            f" strict={b_metrics.get('strict_count', 0)}, "
            f"dedup={b_metrics.get('dedup_unique', 0)}, "
            f"PubMed(intervention)={((b_metrics.get('pubmed') or {}).get('intervention', -1))}",
            status="completed",
        )

        if not tightened.get("ok"):
            tightened = {
                "ok": False,
                "error": "tightened probe failed",
                "metrics": {},
                "files": {},
            }
            _event(emit_stage, "收紧检索", "tightened 探测失败，后续回退 baseline 结果", status="failed")
        else:
            t_metrics = tightened.get("metrics", {})
            _event(
                emit_stage,
                "收紧检索",
                "tightened 完成："
                f" strict={t_metrics.get('strict_count', 0)}, "
                f"dedup={t_metrics.get('dedup_unique', 0)}, "
                f"PubMed(intervention)={((t_metrics.get('pubmed') or {}).get('intervention', -1))}",
                status="completed",
            )

        baseline_strict = int((baseline.get("metrics", {}) or {}).get("strict_count", 0) or 0)
        tightened_strict = int((tightened.get("metrics", {}) or {}).get("strict_count", 0) or 0)
        min_tightened_threshold = max(8, int(round(baseline_strict * 0.15)))
        use_tightened = bool(tightened.get("ok")) and tightened_strict >= min_tightened_threshold
        selected = tightened if use_tightened else baseline
        selected_mode = "tightened" if use_tightened else "baseline"
        if not use_tightened and tightened.get("ok"):
            _event(
                emit_stage,
                "收紧检索",
                f"收紧轮 strict={tightened_strict} 低于阈值 {min_tightened_threshold}，主评估回退 baseline（避免过窄误判）",
                status="completed",
            )

    _event(emit_stage, "去噪", "开始候选池去噪（标题级）")
    strict_path = (selected.get("files", {}) or {}).get("strict_candidates", "")
    dedup_path = (selected.get("files", {}) or {}).get("dedup", "")
    candidate_rows, candidate_pool_meta = _select_candidate_pool_rows(
        strict_csv_path=strict_path,
        dedup_csv_path=dedup_path,
        group_count=len(groups),
        min_rows=int(tuning_cfg.get("candidate_pool_min_rows", max(6, int(mode_spec.priority_limit)))),
        fallback_min_groups=int(tuning_cfg.get("fallback_min_match_groups", max(2, len(groups) - 1))),
    )
    denoise = _denoise_candidate_rows(
        candidate_rows,
        drop_review_protocol=bool(tuning_cfg.get("drop_review_protocol", True)),
        drop_non_effect_design=bool(tuning_cfg.get("drop_non_effect_design", True)),
    )
    denoise["candidate_pool_source"] = candidate_pool_meta.get("pool_source", "strict")
    denoise["candidate_pool_rows"] = candidate_pool_meta.get("pool_rows", len(candidate_rows))
    denoise["candidate_pool_threshold"] = candidate_pool_meta.get("pool_threshold", len(groups))
    _event(
        emit_stage,
        "去噪",
        f"去噪完成：pool={denoise.get('candidate_pool_source', 'strict')}, 输入={denoise.get('total', 0)}, 保留={denoise.get('kept', 0)}, 预计可纳入={denoise.get('estimated_includable_low', 0)}~{denoise.get('estimated_includable_high', 0)}",
        status="completed",
    )

    overlap: Dict[str, Any] = {"ok": True, "query": "", "meta_like_results": [], "errors": []}
    if mode_spec.skip_meta_overlap:
        _event(
            emit_stage,
            "Meta重叠",
            f"{mode_spec.label} 模式跳过 Meta 重叠探测",
            status="completed",
        )
    else:
        _event(emit_stage, "Meta重叠", "开始补充检索已有 Meta/系统综述（web_search）")
        overlap = _meta_overlap_probe(groups=groups, max_results=web_meta_max_results)
        _event(
            emit_stage,
            "Meta重叠",
            f"重叠探测完成：meta_like={len(overlap.get('meta_like_results', []))}",
            status="completed",
        )

    _event(emit_stage, "摘要抽取", f"开始 {mode} 模式证据包构建（摘要与优先阅读清单）")
    evidence_pack = _build_evidence_pack(
        strict_csv_path=strict_path,
        dedup_csv_path=dedup_path,
        groups=groups,
        mode_spec=mode_spec,
        context_text=topic_text,
        from_year_ref=from_year,
        triage_timeout_sec=int(tuning_cfg.get("llm_triage_timeout_sec", settings.llm_triage_timeout_sec)),
        candidate_pool_min_rows=int(tuning_cfg.get("candidate_pool_min_rows", max(6, int(mode_spec.priority_limit)))),
        fallback_min_match_groups=int(tuning_cfg.get("fallback_min_match_groups", max(2, len(groups) - 1))),
        llm_triage_max_rows=int(tuning_cfg.get("llm_triage_max_rows", settings.llm_triage_max_rows)),
        enforce_ai_hard_gate=bool(tuning_cfg.get("enforce_ai_hard_gate", False)),
        enable_ai_sort_boost=bool(tuning_cfg.get("enable_ai_sort_boost", False)),
        enable_journal_prior=bool(tuning_cfg.get("enable_journal_prior", False)),
        enable_final_rank_blend=bool(tuning_cfg.get("enable_final_rank_blend", False)),
        enable_v4_verdict_rerank=bool(tuning_cfg.get("enable_v4_verdict_rerank", False)),
        final_rank_semantic_weight=float(tuning_cfg.get("final_rank_semantic_weight", 0.52)),
        final_rank_priority_weight=float(tuning_cfg.get("final_rank_priority_weight", 0.20)),
        final_rank_ai_weight=float(tuning_cfg.get("final_rank_ai_weight", 0.14)),
        final_rank_journal_weight=float(tuning_cfg.get("final_rank_journal_weight", 0.08)),
        final_rank_recency_weight=float(tuning_cfg.get("final_rank_recency_weight", 0.06)),
    )
    _event(
        emit_stage,
        "摘要抽取",
        f"证据包完成：candidate_unique={((evidence_pack.get('summary') or {}).get('candidate_unique_rows', 0))}, "
        f"abstracts={((evidence_pack.get('summary') or {}).get('abstracts_fetched', 0))}/"
        f"{((evidence_pack.get('summary') or {}).get('abstracts_requested', 0))}, "
        f"llm_triage={(((evidence_pack.get('summary') or {}).get('llm_triage') or {}).get('triaged', 0))}/"
        f"{(((evidence_pack.get('summary') or {}).get('llm_triage') or {}).get('required', 0))}",
        status="completed",
    )

    decision = _decide_deep(
        selected.get("metrics", {}),
        denoise,
        evidence_pack_summary=evidence_pack.get("summary", {}),
    )
    sync_retry_limit = (
        int(settings.quality_lock_max_retries)
        if max_sync_quality_retries is None
        else max(0, int(max_sync_quality_retries))
    )
    retry_used = 0
    while (
        settings.feature_quality_lock_enabled
        and settings.feature_llm_triage_enabled
        and (not bool((decision or {}).get("is_final", True)))
        and retry_used < sync_retry_limit
    ):
        retry_used += 1
        retry_timeout = min(240, int(tuning_cfg.get("llm_triage_timeout_sec", settings.llm_triage_timeout_sec)) + retry_used * 30)
        _event(
            emit_stage,
            "摘要抽取",
            f"质量锁触发：LLM 复核未完成，执行第 {retry_used}/{settings.quality_lock_max_retries} 次补全重试（timeout={retry_timeout}s）",
            status="running",
        )
        if settings.quality_lock_retry_sleep_sec > 0:
            time.sleep(float(settings.quality_lock_retry_sleep_sec))

        evidence_pack = _build_evidence_pack(
            strict_csv_path=strict_path,
            dedup_csv_path=dedup_path,
            groups=groups,
            mode_spec=mode_spec,
            context_text=topic_text,
            from_year_ref=from_year,
            triage_timeout_sec=retry_timeout,
            candidate_pool_min_rows=int(tuning_cfg.get("candidate_pool_min_rows", max(6, int(mode_spec.priority_limit)))),
            fallback_min_match_groups=int(tuning_cfg.get("fallback_min_match_groups", max(2, len(groups) - 1))),
            llm_triage_max_rows=int(tuning_cfg.get("llm_triage_max_rows", settings.llm_triage_max_rows)),
            enforce_ai_hard_gate=bool(tuning_cfg.get("enforce_ai_hard_gate", False)),
            enable_ai_sort_boost=bool(tuning_cfg.get("enable_ai_sort_boost", False)),
            enable_journal_prior=bool(tuning_cfg.get("enable_journal_prior", False)),
            enable_final_rank_blend=bool(tuning_cfg.get("enable_final_rank_blend", False)),
            enable_v4_verdict_rerank=bool(tuning_cfg.get("enable_v4_verdict_rerank", False)),
            final_rank_semantic_weight=float(tuning_cfg.get("final_rank_semantic_weight", 0.52)),
            final_rank_priority_weight=float(tuning_cfg.get("final_rank_priority_weight", 0.20)),
            final_rank_ai_weight=float(tuning_cfg.get("final_rank_ai_weight", 0.14)),
            final_rank_journal_weight=float(tuning_cfg.get("final_rank_journal_weight", 0.08)),
            final_rank_recency_weight=float(tuning_cfg.get("final_rank_recency_weight", 0.06)),
        )
        decision = _decide_deep(
            selected.get("metrics", {}),
            denoise,
            evidence_pack_summary=evidence_pack.get("summary", {}),
        )
        llm_retry = ((evidence_pack.get("summary") or {}).get("llm_triage") or {})
        _event(
            emit_stage,
            "摘要抽取",
            f"补全重试完成：llm_triage={llm_retry.get('triaged', 0)}/{llm_retry.get('required', 0)}",
            status="completed",
        )

    if settings.feature_quality_lock_enabled and settings.feature_llm_triage_enabled and (not bool((decision or {}).get("is_final", True))):
        if not allow_pending_result:
            return {
                "ok": False,
                "error": "quality lock: llm triage incomplete, final result withheld",
                "decision": decision,
                "selected": selected,
                "denoise": denoise,
                "evidence_pack_summary": evidence_pack.get("summary", {}),
                "selected_mode": selected_mode,
                "retry_used": retry_used,
            }
        llm_triage = ((evidence_pack.get("summary") or {}).get("llm_triage") or {})
        _event(
            emit_stage,
            "摘要抽取",
            f"LLM 复核尚未完成（{llm_triage.get('triaged', 0)}/{llm_triage.get('required', 0)}），先返回阶段性报告并继续补全。",
            status="running",
        )

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    evidence_files = _write_evidence_pack_artifacts(run_slug=run_slug, ts=ts, mode=mode, pack=evidence_pack)
    report_path = OUTPUTS_DIR / f"deep_{run_slug}_{ts}_report.md"
    report_text = _build_detailed_report(
        topic_text=topic_text,
        groups=groups,
        from_year=from_year,
        top_n=top_n,
        baseline=baseline,
        tightened=tightened,
        selected=selected,
        denoise=denoise,
        overlap=overlap,
        decision=decision,
        selected_mode=selected_mode,
        analysis_mode=mode,
        evidence_pack=evidence_pack,
        evidence_files=evidence_files,
        report_path=report_path,
    )
    report_path.write_text(report_text, encoding="utf-8")
    _event(emit_stage, "报告生成", f"报告已生成：{report_path.relative_to(REPO_ROOT)}", status="completed")
    is_final = bool((decision or {}).get("is_final", True))
    processing = not is_final
    llm_triage = ((evidence_pack.get("summary") or {}).get("llm_triage") or {})
    processing_note = ""
    if processing:
        processing_note = (
            "阶段性报告已返回，LLM 复核仍在处理中"
            f"（{llm_triage.get('triaged', 0)}/{llm_triage.get('required', 0)}）。"
        )

    return {
        "ok": True,
        "topic_groups": groups,
        "tightened_topic_groups": tightened_groups,
        "from_year": from_year,
        "top_n": top_n,
        "analysis_mode": mode,
        "baseline": baseline,
        "tightened": tightened,
        "selected": selected,
        "denoise": denoise,
        "overlap": overlap,
        "evidence_pack_summary": evidence_pack.get("summary", {}),
        "priority_preview": _build_priority_preview(evidence_pack, limit=20),
        "evidence_files": evidence_files,
        "tuning_applied": tuning_cfg,
        "decision": decision,
        "selected_mode": selected_mode,
        "strict_preview": _extract_title_rows(strict_path, limit=10) if strict_path else [],
        "report_path": str(report_path.relative_to(REPO_ROOT)),
        "report_markdown": report_text,
        "processing": processing,
        "processing_note": processing_note,
        "retry_used": retry_used,
    }


def deep_probe_topic_v3_experimental(
    topic_groups: Any = None,
    topic_text: str = "",
    from_year: Optional[int] = None,
    top_n: Optional[int] = None,
    analysis_mode: str = "standard",
    tag: Optional[str] = None,
    web_meta_max_results: int = 8,
    emit_stage: Optional[Callable[[Dict[str, Any]], None]] = None,
    max_sync_quality_retries: Optional[int] = None,
    allow_pending_result: bool = True,
    tuning: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not settings.feature_experimental_pipeline_enabled:
        return {
            "ok": False,
            "error": "experimental pipeline disabled by feature flag",
            "pipeline_version": "v3_experimental",
        }

    _ensure_output_dir()
    mode_spec = get_mode_spec(analysis_mode or settings.default_analysis_mode or "standard")
    mode = mode_spec.id
    from_year = int(from_year or settings.default_from_year)
    top_n = int(top_n or settings.default_top_n)
    top_n = max(20, min(top_n, 300))
    groups = _normalize_topic_groups(topic_groups) if topic_groups is not None else _topic_groups_from_text(topic_text)
    run_slug = slugify(tag or "_".join([g[0] for g in groups[:3]]) or "deep_probe_v3")
    anchor_top_n = min(top_n, int(settings.agentic_anchor_top_n))

    _event(emit_stage, "Agent编排", "v3 实验流水线启动（Anchor -> LLM扩词 -> DeepProbe）")

    _event(emit_stage, "Agent.Anchor", f"执行锚点预检索（top_n={anchor_top_n}）")
    anchor_probe = probe_topic_v2(
        topic_groups=groups,
        from_year=from_year,
        top_n=anchor_top_n,
        tag=f"deep_{run_slug}_anchor",
    )
    if not anchor_probe.get("ok"):
        _event(emit_stage, "Agent.Anchor", "锚点预检索失败", status="failed")
        return {
            "ok": False,
            "error": "anchor probe failed",
            "pipeline_version": "v3_experimental",
            "anchor_probe": anchor_probe,
        }
    anchor_metrics = anchor_probe.get("metrics", {}) if isinstance(anchor_probe, dict) else {}
    anchor_rows = _collect_anchor_rows_from_probe(anchor_probe, group_count=len(groups), limit=40)
    _event(
        emit_stage,
        "Agent.Anchor",
        f"锚点预检索完成：strict={anchor_metrics.get('strict_count', 0)}, medium+={anchor_metrics.get('medium_plus_count', 0)}, anchors={len(anchor_rows)}",
        status="completed",
    )

    _event(
        emit_stage,
        "Agent.Expand",
        "执行 LLM 扩词（内容放开，仅限制 JSON 格式）",
    )
    # v3 retrieval policy: expansion always runs in direct-wide mode (mt12).
    v3_expand_terms_per_group = 12
    expansion = _llm_expand_topic_groups_open(
        topic_text=topic_text,
        groups=groups,
        anchor_rows=anchor_rows,
        max_terms_per_group=v3_expand_terms_per_group,
        timeout_sec=int(settings.agentic_expand_llm_timeout_sec),
    )
    expanded_groups = expansion.get("expanded_groups", groups) if isinstance(expansion, dict) else groups
    if not isinstance(expanded_groups, list) or not expanded_groups:
        expanded_groups = groups
    _event(
        emit_stage,
        "Agent.Expand",
        f"扩词完成：added_terms={expansion.get('added_terms', 0) if isinstance(expansion, dict) else 0}, group_count={len(expanded_groups)}",
        status="completed" if expansion.get("ok") else "failed",
    )

    v3_tuning = dict(tuning) if isinstance(tuning, dict) else {}
    # v3: keep v2 untouched; enable AI specificity and journal prior by default for experimental pipeline.
    v3_tuning.setdefault("enforce_ai_hard_gate", True)
    v3_tuning.setdefault("enable_ai_sort_boost", True)
    v3_tuning.setdefault("enable_journal_prior", True)
    # Keep standard/deep output wide enough for practical user-side shortlist selection.
    if mode == "standard":
        v3_tuning.setdefault("candidate_pool_min_rows", 40)
    elif mode == "deep":
        v3_tuning.setdefault("candidate_pool_min_rows", 40)
    else:
        v3_tuning.setdefault("candidate_pool_min_rows", 20)
    v3_tuning.setdefault("fallback_min_match_groups", 2)
    v3_tuning.setdefault("enable_final_rank_blend", True)
    v3_tuning.setdefault("final_rank_semantic_weight", 0.46)
    v3_tuning.setdefault("final_rank_priority_weight", 0.20)
    v3_tuning.setdefault("final_rank_ai_weight", 0.12)
    v3_tuning.setdefault("final_rank_journal_weight", 0.10)
    v3_tuning.setdefault("final_rank_recency_weight", 0.12)

    _event(emit_stage, "Agent.Retrieve", f"进入 deep pipeline 主流程（mode={mode}, top_n={top_n}）")
    core = deep_probe_topic_v2(
        topic_groups=expanded_groups,
        topic_text=topic_text,
        from_year=from_year,
        top_n=top_n,
        analysis_mode=mode,
        tag=f"deep_{run_slug}_v3main",
        web_meta_max_results=web_meta_max_results,
        emit_stage=emit_stage,
        max_sync_quality_retries=max_sync_quality_retries,
        allow_pending_result=allow_pending_result,
        tuning=v3_tuning,
    )
    if not core.get("ok"):
        core["pipeline_version"] = "v3_experimental"
        core["anchor_probe"] = anchor_probe
        core["expansion"] = expansion
        return core

    core["pipeline_version"] = "v3_experimental"
    core["original_topic_groups"] = groups
    core["expanded_topic_groups"] = expanded_groups
    core["anchor_probe"] = {
        "top_n": anchor_top_n,
        "strict_count": int(anchor_metrics.get("strict_count", 0) or 0),
        "medium_plus_count": int(anchor_metrics.get("medium_plus_count", 0) or 0),
        "dedup_unique": int(anchor_metrics.get("dedup_unique", 0) or 0),
        "preview": anchor_probe.get("strict_preview", []),
    }
    core["expansion"] = {
        "ok": bool(expansion.get("ok")) if isinstance(expansion, dict) else False,
        "error": str(expansion.get("error", "")) if isinstance(expansion, dict) else "",
        "added_terms": int(expansion.get("added_terms", 0) or 0) if isinstance(expansion, dict) else 0,
        "max_terms_per_group": int(v3_expand_terms_per_group),
        "cache_hit": bool(expansion.get("cache_hit", False)) if isinstance(expansion, dict) else False,
        "prefill_added_terms": int(expansion.get("prefill_added_terms", 0) or 0) if isinstance(expansion, dict) else 0,
        "llm_added_terms": int(expansion.get("llm_added_terms", 0) or 0) if isinstance(expansion, dict) else 0,
        "mesh_umls_prefill_stats": expansion.get("mesh_umls_prefill_stats", {}) if isinstance(expansion, dict) else {},
    }

    report_text = str(core.get("report_markdown", "")).strip()
    if report_text:
        header = [
            f"- pipeline_version=v3_experimental",
            f"- anchor_top_n={anchor_top_n}",
            f"- llm_expand_ok={core.get('expansion', {}).get('ok', False)}",
            f"- llm_expand_added_terms={core.get('expansion', {}).get('added_terms', 0)}",
            f"- llm_expand_max_terms_per_group={core.get('expansion', {}).get('max_terms_per_group', 0)}",
            f"- llm_expand_cache_hit={core.get('expansion', {}).get('cache_hit', False)}",
            f"- prefill_added_terms={core.get('expansion', {}).get('prefill_added_terms', 0)}",
            f"- llm_added_terms={core.get('expansion', {}).get('llm_added_terms', 0)}",
        ]
        report_text = "实验流程信息\n" + "\n".join(header) + "\n\n" + report_text
        core["report_markdown"] = report_text
        report_rel = str(core.get("report_path", "")).strip()
        if report_rel:
            rp = _resolve_safe_path(report_rel)
            rp.write_text(report_text, encoding="utf-8")

    _event(emit_stage, "Agent编排", "v3 实验流水线完成", status="completed")
    return core


def deep_probe_topic_v4_experimental(
    topic_groups: Any = None,
    topic_text: str = "",
    from_year: Optional[int] = None,
    top_n: Optional[int] = None,
    analysis_mode: str = "standard",
    tag: Optional[str] = None,
    web_meta_max_results: int = 8,
    emit_stage: Optional[Callable[[Dict[str, Any]], None]] = None,
    max_sync_quality_retries: Optional[int] = None,
    allow_pending_result: bool = True,
    tuning: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if not settings.feature_experimental_pipeline_enabled:
        return {
            "ok": False,
            "error": "experimental pipeline disabled by feature flag",
            "pipeline_version": "v4_experimental",
        }

    v4_tuning = dict(tuning) if isinstance(tuning, dict) else {}
    mode = str(analysis_mode or settings.default_analysis_mode or "standard").strip().lower()
    v4_tuning.setdefault("enforce_ai_hard_gate", True)
    v4_tuning.setdefault("enable_ai_sort_boost", True)
    v4_tuning.setdefault("enable_journal_prior", True)
    if mode in {"standard", "deep"}:
        v4_tuning.setdefault("candidate_pool_min_rows", 40)
    else:
        v4_tuning.setdefault("candidate_pool_min_rows", 20)
    v4_tuning.setdefault("fallback_min_match_groups", 2)
    v4_tuning.setdefault("enable_final_rank_blend", True)
    v4_tuning.setdefault("enable_v4_verdict_rerank", True)
    v4_tuning.setdefault("final_rank_semantic_weight", 0.46)
    v4_tuning.setdefault("final_rank_priority_weight", 0.20)
    v4_tuning.setdefault("final_rank_ai_weight", 0.12)
    v4_tuning.setdefault("final_rank_journal_weight", 0.10)
    v4_tuning.setdefault("final_rank_recency_weight", 0.12)

    _event(emit_stage, "Agent编排", "v4 实验流水线启动（在 v3 基础上增加 verdict-aware rerank）")
    core = deep_probe_topic_v3_experimental(
        topic_groups=topic_groups,
        topic_text=topic_text,
        from_year=from_year,
        top_n=top_n,
        analysis_mode=analysis_mode,
        tag=tag,
        web_meta_max_results=web_meta_max_results,
        emit_stage=emit_stage,
        max_sync_quality_retries=max_sync_quality_retries,
        allow_pending_result=allow_pending_result,
        tuning=v4_tuning,
    )
    if not core.get("ok"):
        core["pipeline_version"] = "v4_experimental"
        core["v4_verdict_rerank_enabled"] = True
        return core

    core["pipeline_version"] = "v4_experimental"
    core["v4_verdict_rerank_enabled"] = True
    core["v4_tuning_applied"] = v4_tuning

    report_text = str(core.get("report_markdown", "")).strip()
    if report_text:
        report_text = report_text.replace("pipeline_version=v3_experimental", "pipeline_version=v4_experimental", 1)
        if "- v4_verdict_rerank=true" not in report_text:
            report_text = (
                "V4实验流程信息\n"
                "- pipeline_version=v4_experimental\n"
                "- v4_verdict_rerank=true\n\n"
                + report_text
            )
        core["report_markdown"] = report_text
        report_rel = str(core.get("report_path", "")).strip()
        if report_rel:
            rp = _resolve_safe_path(report_rel)
            rp.write_text(report_text, encoding="utf-8")

    _event(emit_stage, "Agent编排", "v4 实验流水线完成", status="completed")
    return core


def _strip_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", "", raw or "")
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _extract_real_url(href: str) -> str:
    if not href:
        return ""
    href = html.unescape(href).strip()
    if href.startswith("//"):
        href = "https:" + href
    # DuckDuckGo redirect URL format: /l/?uddg=ENCODED_URL
    parsed = urlparse(href)
    qs = parse_qs(parsed.query or "")
    uddg = qs.get("uddg", [])
    if uddg:
        return unquote(uddg[0]).strip()
    if href.startswith("/"):
        return "https://duckduckgo.com" + href
    return href


def _duckduckgo_search(query: str, max_results: int) -> List[Dict[str, str]]:
    url = "https://html.duckduckgo.com/html/"
    headers = {"User-Agent": "Mozilla/5.0 (MetaFeasibilityAgentV2)"}
    r = requests.get(url, params={"q": query}, headers=headers, timeout=30)
    r.raise_for_status()
    body = r.text

    pattern = re.compile(
        r'<a[^>]*class="result__a"[^>]*href="(?P<href>[^"]+)"[^>]*>(?P<title>.*?)</a>(?P<tail>.*?)(?=<a[^>]*class="result__a"|$)',
        re.S | re.I,
    )
    out: List[Dict[str, str]] = []
    seen = set()
    for m in pattern.finditer(body):
        href = _extract_real_url(m.group("href"))
        if not href or href in seen:
            continue
        title = _strip_html(m.group("title"))
        tail = m.group("tail") or ""
        sm = re.search(r'class="result__snippet"[^>]*>(.*?)</(?:a|div)>', tail, re.S | re.I)
        snippet = _strip_html(sm.group(1) if sm else "")
        if not title:
            continue
        seen.add(href)
        out.append(
            {
                "title": title,
                "url": href,
                "snippet": snippet,
                "source": "duckduckgo",
            }
        )
        if len(out) >= max_results:
            break
    return out


def _wikipedia_search(query: str, max_results: int) -> List[Dict[str, str]]:
    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "format": "json",
        "utf8": "1",
        "srlimit": max_results,
    }
    r = requests.get(url, params=params, timeout=25)
    r.raise_for_status()
    data = r.json()
    rows = data.get("query", {}).get("search", []) or []
    out: List[Dict[str, str]] = []
    for row in rows:
        title = str(row.get("title", "")).strip()
        if not title:
            continue
        snippet = _strip_html(str(row.get("snippet", "")))
        out.append(
            {
                "title": title,
                "url": f"https://en.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}",
                "snippet": snippet,
                "source": "wikipedia",
            }
        )
        if len(out) >= max_results:
            break
    return out


def web_search(query: str, max_results: int = 8) -> Dict[str, Any]:
    q = (query or "").strip()
    if len(q) < 2:
        return {"ok": False, "error": "query is too short"}
    max_results = max(1, min(int(max_results), 20))

    results: List[Dict[str, str]] = []
    errors: List[str] = []

    try:
        results.extend(_duckduckgo_search(q, max_results=max_results))
    except Exception as e:
        errors.append(f"duckduckgo_error: {e}")

    if len(results) < max_results:
        try:
            wiki_rows = _wikipedia_search(q, max_results=max_results)
            seen = {r["url"] for r in results}
            for row in wiki_rows:
                if row["url"] in seen:
                    continue
                results.append(row)
                seen.add(row["url"])
                if len(results) >= max_results:
                    break
        except Exception as e:
            errors.append(f"wikipedia_error: {e}")

    return {
        "ok": len(results) > 0,
        "query": q,
        "max_results": max_results,
        "results": results[:max_results],
        "errors": errors,
    }


TOOL_REGISTRY = {
    "probe_topic_v2": probe_topic_v2,
    "deep_probe_topic_v2": deep_probe_topic_v2,
    "deep_probe_topic_v3_experimental": deep_probe_topic_v3_experimental,
    "deep_probe_topic_v4_experimental": deep_probe_topic_v4_experimental,
    "read_artifact": read_artifact,
    "list_recent_runs": list_recent_runs,
    "web_search": web_search,
}


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "probe_topic_v2",
            "description": "Run V2 multi-database feasibility probe for a meta-analysis topic.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic_groups": {
                        "type": "array",
                        "description": "Keyword groups (synonyms per group). Example: [[\"school bullying\",\"bullying\"],[\"bystander\"],[\"children\",\"primary school\"]]",
                        "items": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 1,
                        },
                        "minItems": 2,
                        "maxItems": 6,
                    },
                    "from_year": {"type": "integer", "minimum": 1900, "maximum": 3000},
                    "top_n": {"type": "integer", "minimum": 20, "maximum": 300},
                    "tag": {"type": "string"},
                },
                "required": ["topic_groups"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "deep_probe_topic_v2",
            "description": "Run deep multi-stage feasibility pipeline: broad -> tightened -> denoise -> meta-overlap -> detailed report.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic_groups": {
                        "type": "array",
                        "description": "Optional keyword groups (synonyms per group).",
                        "items": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 1,
                        },
                        "minItems": 2,
                        "maxItems": 6,
                    },
                    "topic_text": {"type": "string", "description": "Natural-language topic input. Used when topic_groups not provided."},
                    "from_year": {"type": "integer", "minimum": 1900, "maximum": 3000},
                    "top_n": {"type": "integer", "minimum": 20, "maximum": 300},
                    "analysis_mode": {"type": "string", "description": "lite | standard | deep"},
                    "tag": {"type": "string"},
                    "web_meta_max_results": {"type": "integer", "minimum": 3, "maximum": 12},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "deep_probe_topic_v3_experimental",
            "description": "Run experimental deep pipeline with anchor-first pre-query + LLM open-content expansion + v2 deep evaluation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic_groups": {
                        "type": "array",
                        "description": "Optional keyword groups (synonyms per group).",
                        "items": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 1,
                        },
                        "minItems": 2,
                        "maxItems": 6,
                    },
                    "topic_text": {"type": "string", "description": "Natural-language topic input. Used when topic_groups not provided."},
                    "from_year": {"type": "integer", "minimum": 1900, "maximum": 3000},
                    "top_n": {"type": "integer", "minimum": 20, "maximum": 300},
                    "analysis_mode": {"type": "string", "description": "lite | standard | deep"},
                    "tag": {"type": "string"},
                    "web_meta_max_results": {"type": "integer", "minimum": 3, "maximum": 12},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "deep_probe_topic_v4_experimental",
            "description": "Run v4 experimental pipeline: v3 full workflow + verdict-aware final rerank prioritizing include/background/exclude ordering.",
            "parameters": {
                "type": "object",
                "properties": {
                    "topic_groups": {
                        "type": "array",
                        "description": "Optional keyword groups (synonyms per group).",
                        "items": {
                            "type": "array",
                            "items": {"type": "string"},
                            "minItems": 1,
                        },
                        "minItems": 2,
                        "maxItems": 6,
                    },
                    "topic_text": {"type": "string", "description": "Natural-language topic input. Used when topic_groups not provided."},
                    "from_year": {"type": "integer", "minimum": 1900, "maximum": 3000},
                    "top_n": {"type": "integer", "minimum": 20, "maximum": 300},
                    "analysis_mode": {"type": "string", "description": "lite | standard | deep"},
                    "tag": {"type": "string"},
                    "web_meta_max_results": {"type": "integer", "minimum": 3, "maximum": 12},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_artifact",
            "description": "Read generated output files such as summary.md, counts.json, strict_candidates.csv",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "max_chars": {"type": "integer", "minimum": 200, "maximum": 50000},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_recent_runs",
            "description": "List recent probe run artifacts from outputs directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "Run a general web search for supplemental context beyond academic database APIs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query text"},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 20},
                },
                "required": ["query"],
            },
        },
    },
]

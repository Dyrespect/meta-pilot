from __future__ import annotations

import json
import os
from pathlib import Path
from dataclasses import dataclass

try:
    import tomllib  # Python 3.11+
except Exception:  # pragma: no cover
    tomllib = None


def _read_codex_config() -> dict:
    p = Path.home() / ".codex" / "config.toml"
    if not p.exists() or tomllib is None:
        return {}
    try:
        return tomllib.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _read_codex_auth_key() -> str:
    p = Path.home() / ".codex" / "auth.json"
    if not p.exists():
        return ""
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return str(data.get("OPENAI_API_KEY", "")).strip()
    except Exception:
        return ""


def _resolve_from_codex(cfg: dict) -> tuple[str, str, str, str]:
    model = str(cfg.get("model", "")).strip()
    reasoning_effort = str(cfg.get("model_reasoning_effort", "")).strip().lower()
    provider_name = str(cfg.get("model_provider", "")).strip()
    providers = cfg.get("model_providers", {}) if isinstance(cfg, dict) else {}
    provider_cfg = providers.get(provider_name, {}) if isinstance(providers, dict) else {}
    base_url = str(provider_cfg.get("base_url", "")).strip()
    wire_api = str(provider_cfg.get("wire_api", "")).strip()
    return model, base_url, wire_api, reasoning_effort


@dataclass
class Settings:
    _codex_cfg: dict = None  # type: ignore[assignment]
    _codex_model: str = ""
    _codex_base_url: str = ""
    _codex_wire_api: str = ""
    _codex_reasoning_effort: str = ""

    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = ""
    openai_wire_api: str = ""
    openai_reasoning_effort: str = ""
    temperature: float = float(os.getenv("AGENT_TEMPERATURE", "0.2"))
    max_tool_rounds: int = int(os.getenv("AGENT_MAX_TOOL_ROUNDS", "6"))
    default_from_year: int = int(os.getenv("DEFAULT_FROM_YEAR", "2010"))
    default_top_n: int = int(os.getenv("DEFAULT_TOP_N", "150"))
    default_analysis_mode: str = os.getenv("DEFAULT_ANALYSIS_MODE", "standard").strip().lower() or "standard"
    feature_file_upload_enabled: bool = os.getenv("FEATURE_FILE_UPLOAD_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_image_understanding_enabled: bool = os.getenv("FEATURE_IMAGE_UNDERSTANDING_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_image_ocr_enabled: bool = os.getenv("FEATURE_IMAGE_OCR_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_llm_triage_enabled: bool = os.getenv("FEATURE_LLM_TRIAGE_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_quality_lock_enabled: bool = os.getenv("FEATURE_QUALITY_LOCK_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_result_cache_enabled: bool = os.getenv("FEATURE_RESULT_CACHE_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_semantic_retrieval_enabled: bool = os.getenv("FEATURE_SEMANTIC_RETRIEVAL_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_experimental_pipeline_enabled: bool = os.getenv("FEATURE_EXPERIMENTAL_PIPELINE_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_journal_prior_enabled: bool = os.getenv("FEATURE_JOURNAL_PRIOR_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_ai_hard_gate_enabled: bool = os.getenv("FEATURE_AI_HARD_GATE_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_ai_sort_boost_enabled: bool = os.getenv("FEATURE_AI_SORT_BOOST_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_open_llm_expansion_enabled: bool = os.getenv("FEATURE_OPEN_LLM_EXPANSION_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_mesh_umls_expansion_enabled: bool = os.getenv("FEATURE_MESH_UMLS_EXPANSION_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    feature_embedding_neighbor_expansion_enabled: bool = os.getenv("FEATURE_EMBEDDING_NEIGHBOR_EXPANSION_ENABLED", "true").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }
    default_pipeline_version: str = os.getenv("DEFAULT_PIPELINE_VERSION", "v2").strip().lower() or "v2"
    image_ocr_engine: str = os.getenv("IMAGE_OCR_ENGINE", "auto").strip().lower() or "auto"
    llm_triage_max_rows: int = int(os.getenv("LLM_TRIAGE_MAX_ROWS", "36"))
    llm_triage_abstract_chars: int = int(os.getenv("LLM_TRIAGE_ABSTRACT_CHARS", "1200"))
    llm_triage_batch_size: int = int(os.getenv("LLM_TRIAGE_BATCH_SIZE", "12"))
    llm_triage_workers: int = int(os.getenv("LLM_TRIAGE_WORKERS", "2"))
    llm_triage_timeout_sec: int = int(os.getenv("LLM_TRIAGE_TIMEOUT_SEC", "90"))
    agentic_anchor_top_n: int = int(os.getenv("AGENTIC_ANCHOR_TOP_N", "120"))
    agentic_expand_max_terms_per_group: int = int(os.getenv("AGENTIC_EXPAND_MAX_TERMS_PER_GROUP", "12"))
    agentic_expand_llm_timeout_sec: int = int(os.getenv("AGENTIC_EXPAND_LLM_TIMEOUT_SEC", "90"))
    umls_api_key: str = os.getenv("UMLS_API_KEY", "").strip()
    mesh_lookup_limit: int = int(os.getenv("MESH_LOOKUP_LIMIT", "6"))
    umls_lookup_limit: int = int(os.getenv("UMLS_LOOKUP_LIMIT", "6"))
    expansion_neighbor_top_k: int = int(os.getenv("EXPANSION_NEIGHBOR_TOP_K", "8"))
    expansion_seed_phrase_limit: int = int(os.getenv("EXPANSION_SEED_PHRASE_LIMIT", "80"))
    dashscope_api_key: str = os.getenv("DASHSCOPE_API_KEY", "").strip()
    dashscope_base_url: str = os.getenv("DASHSCOPE_BASE_URL", "https://dashscope.aliyuncs.com").strip()
    dashscope_embedding_model: str = os.getenv("DASHSCOPE_EMBEDDING_MODEL", "text-embedding-v4").strip()
    dashscope_embedding_dimensions: int = int(os.getenv("DASHSCOPE_EMBEDDING_DIMENSIONS", "1024"))
    dashscope_embedding_batch_size: int = int(os.getenv("DASHSCOPE_EMBEDDING_BATCH_SIZE", "8"))
    dashscope_rerank_model: str = os.getenv("DASHSCOPE_RERANK_MODEL", "gte-rerank-v2").strip()
    dashscope_rerank_top_n: int = int(os.getenv("DASHSCOPE_RERANK_TOP_N", "80"))
    semantic_vector_db_path: str = os.getenv("SEMANTIC_VECTOR_DB_PATH", "outputs/_cache/semantic_vectors.sqlite").strip()
    semantic_recall_top_k: int = int(os.getenv("SEMANTIC_RECALL_TOP_K", "120"))
    semantic_rerank_candidates: int = int(os.getenv("SEMANTIC_RERANK_CANDIDATES", "80"))
    semantic_text_max_chars: int = int(os.getenv("SEMANTIC_TEXT_MAX_CHARS", "1800"))
    journal_mapping_csv_path: str = os.getenv(
        "JOURNAL_MAPPING_CSV_PATH",
        "config/journal_mapping/cas_journal_mapping_latest_pref_2025.csv",
    ).strip()
    ai_signal_lexicon_path: str = os.getenv(
        "AI_SIGNAL_LEXICON_PATH",
        "config/ai_signal/ai_signal_lexicon.json",
    ).strip()
    title_triage_lexicon_path: str = os.getenv(
        "TITLE_TRIAGE_LEXICON_PATH",
        "config/title_triage/title_triage_lexicon.json",
    ).strip()
    quality_lock_max_retries: int = int(os.getenv("QUALITY_LOCK_MAX_RETRIES", "2"))
    quality_lock_retry_sleep_sec: float = float(os.getenv("QUALITY_LOCK_RETRY_SLEEP_SEC", "1.0"))
    max_upload_mb: int = int(os.getenv("MAX_UPLOAD_MB", "20"))

    def __post_init__(self) -> None:
        self._codex_cfg = _read_codex_config()
        (
            self._codex_model,
            self._codex_base_url,
            self._codex_wire_api,
            self._codex_reasoning_effort,
        ) = _resolve_from_codex(self._codex_cfg)

        self.openai_api_key = (
            os.getenv("OPENAI_API_KEY", "").strip()
            or _read_codex_auth_key()
        )
        self.openai_base_url = (
            os.getenv("OPENAI_BASE_URL", "").strip()
            or self._codex_base_url
            or "https://api.openai.com/v1"
        )
        self.openai_model = (
            os.getenv("OPENAI_MODEL", "").strip()
            or self._codex_model
            or "gpt-5"
        )
        self.openai_wire_api = (
            os.getenv("OPENAI_WIRE_API", "").strip().lower()
            or self._codex_wire_api.strip().lower()
            or "chat_completions"
        )
        self.openai_reasoning_effort = (
            os.getenv("OPENAI_REASONING_EFFORT", "").strip().lower()
            or self._codex_reasoning_effort
            or "xhigh"
        )
        self.llm_triage_max_rows = max(0, min(int(self.llm_triage_max_rows), 120))
        self.llm_triage_abstract_chars = max(200, min(int(self.llm_triage_abstract_chars), 6000))
        self.llm_triage_batch_size = max(1, min(int(self.llm_triage_batch_size), 40))
        self.llm_triage_workers = max(1, min(int(self.llm_triage_workers), 8))
        self.llm_triage_timeout_sec = max(20, min(int(self.llm_triage_timeout_sec), 180))
        if self.default_pipeline_version not in {"v2", "v3_experimental", "v4_experimental"}:
            self.default_pipeline_version = "v2"
        self.agentic_anchor_top_n = max(20, min(int(self.agentic_anchor_top_n), 300))
        self.agentic_expand_max_terms_per_group = max(4, min(int(self.agentic_expand_max_terms_per_group), 24))
        self.agentic_expand_llm_timeout_sec = max(20, min(int(self.agentic_expand_llm_timeout_sec), 240))
        self.mesh_lookup_limit = max(1, min(int(self.mesh_lookup_limit), 12))
        self.umls_lookup_limit = max(1, min(int(self.umls_lookup_limit), 12))
        self.expansion_neighbor_top_k = max(1, min(int(self.expansion_neighbor_top_k), 20))
        self.expansion_seed_phrase_limit = max(20, min(int(self.expansion_seed_phrase_limit), 200))
        self.dashscope_base_url = (self.dashscope_base_url or "").strip().rstrip("/") or "https://dashscope.aliyuncs.com"
        self.dashscope_embedding_model = (self.dashscope_embedding_model or "").strip() or "text-embedding-v4"
        self.dashscope_rerank_model = (self.dashscope_rerank_model or "").strip() or "gte-rerank-v2"
        self.dashscope_embedding_dimensions = max(128, min(int(self.dashscope_embedding_dimensions), 3072))
        self.dashscope_embedding_batch_size = max(1, min(int(self.dashscope_embedding_batch_size), 10))
        self.dashscope_rerank_top_n = max(1, min(int(self.dashscope_rerank_top_n), 200))
        self.semantic_recall_top_k = max(10, min(int(self.semantic_recall_top_k), 400))
        self.semantic_rerank_candidates = max(5, min(int(self.semantic_rerank_candidates), 200))
        self.semantic_rerank_candidates = min(self.semantic_rerank_candidates, self.semantic_recall_top_k)
        self.semantic_text_max_chars = max(200, min(int(self.semantic_text_max_chars), 6000))
        self.journal_mapping_csv_path = (
            (self.journal_mapping_csv_path or "").strip()
            or "config/journal_mapping/cas_journal_mapping_latest_pref_2025.csv"
        )
        self.ai_signal_lexicon_path = (
            (self.ai_signal_lexicon_path or "").strip()
            or "config/ai_signal/ai_signal_lexicon.json"
        )
        self.title_triage_lexicon_path = (
            (self.title_triage_lexicon_path or "").strip()
            or "config/title_triage/title_triage_lexicon.json"
        )
        self.quality_lock_max_retries = max(0, min(int(self.quality_lock_max_retries), 6))
        self.quality_lock_retry_sleep_sec = max(0.0, min(float(self.quality_lock_retry_sleep_sec), 10.0))


settings = Settings()

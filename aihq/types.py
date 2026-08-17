from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from enum import Enum
from typing import Any, Iterable, Protocol


class TaskClass(str, Enum):
    CASUAL = "casual"
    CONVERSATION = "conversation"
    BRAINSTORM = "brainstorm"
    CREATIVE = "creative"
    RESEARCH = "research"
    DEEP_RESEARCH = "deep_research"
    CODING = "coding"
    DEBUGGING = "debugging"
    ARCHITECTURE = "architecture"
    PLANNING = "planning"
    SUMMARIZATION = "summarization"
    CLASSIFICATION = "classification"
    EXTRACTION = "extraction"
    TRANSLATION = "translation"
    DATA_ANALYSIS = "data_analysis"
    AGENTIC_EXECUTION = "agentic_execution"
    TRIVIAL = "trivial"
    EXPLANATION = "explanation"
    CALCULATION = "calculation"
    LOOKUP = "lookup"
    TRANSFORMATION = "transformation"
    WRITING = "writing"
    REFACTORING = "refactoring"
    TESTING = "testing"
    SECURITY = "security"
    DEPENDENCY_ANALYSIS = "dependency_analysis"
    DOCUMENTATION = "documentation"
    SYNTHESIS = "synthesis"
    COMPARISON = "comparison"
    LEARNING = "learning"
    HARDWARE = "hardware"
    ELECTRONICS = "electronics"
    ROBOTICS = "robotics"
    GAME_DEVELOPMENT = "game_development"
    UI_UX = "ui_ux"
    IMAGE_ANALYSIS = "image_analysis"
    DOCUMENT_ANALYSIS = "document_analysis"
    REPOSITORY_ANALYSIS = "repository_analysis"
    AUTOMATION = "automation"
    LOCAL_OFFLINE = "local_offline"


class TaskMode(str, Enum):
    CHAT = "CHAT"
    THINK = "THINK"
    RESEARCH = "RESEARCH"
    BUILD = "BUILD"
    CODE = "CODE"
    DEBUG = "DEBUG"
    PLAN = "PLAN"
    EXECUTE = "EXECUTE"
    MONITOR = "MONITOR"
    REVIEW = "REVIEW"


class Complexity(str, Enum):
    SIMPLE = "simple"
    MEDIUM = "medium"
    COMPLEX = "complex"


class FormatMode(str, Enum):
    CONVERSATIONAL = "conversational"
    PARAGRAPHS = "paragraphs"
    BULLETS = "bullets"
    NUMBERED_STEPS = "numbered_steps"
    COMPARISON_TABLE = "comparison_table"
    TECHNICAL = "technical"
    RESEARCH = "research"
    BRAINSTORM = "brainstorm"
    CHECKLIST = "checklist"
    DECISION_MATRIX = "decision_matrix"
    TIMELINE = "timeline"
    CODE = "code"
    MIXED = "mixed"


class Emotion(str, Enum):
    NEUTRAL = "neutral"
    EXCITED = "excited"
    FRUSTRATED = "frustrated"
    CONFUSED = "confused"
    DISAPPOINTED = "disappointed"
    CURIOUS = "curious"
    OVERWHELMED = "overwhelmed"
    ANGRY = "angry"
    SAD = "sad"
    ANXIOUS = "anxious"
    PLAYFUL = "playful"
    MOTIVATED = "motivated"
    TIRED = "tired"
    UNCERTAIN = "uncertain"


class Stance(str, Enum):
    AGREE = "agree"
    MOSTLY_AGREE = "mostly_agree"
    MIXED = "mixed"
    UNCERTAIN = "uncertain"
    DISAGREE = "disagree"
    STRONGLY_DISAGREE = "strongly_disagree"


class MemoryLayer(str, Enum):
    CORE = "core"
    PROJECT = "project"
    CONVERSATION = "conversation"
    EPISODIC = "episodic"
    TEMPORARY = "temporary"
    DECISION = "decision"
    RESEARCH = "research"
    TASK = "task"
    FAILURE = "failure"
    MODEL = "model"
    USER = "user"


class MemoryAction(str, Enum):
    STORE = "store"
    STORE_TEMPORARILY = "store_temporarily"
    DONT_STORE = "dont_store"
    UPDATE_EXISTING = "update_existing"
    MERGE_EXISTING = "merge_existing"


class ApprovalPolicy(str, Enum):
    SUGGEST = "suggest"
    ASK = "ask_permission"
    AUTO = "execute_automatically"


class OperatingMode(str, Enum):
    ULTRA_FREE = "ultra_free"
    FREE = "free"
    FREE_MAX = "free_max"
    SMART = "smart"
    BALANCED = "balanced"
    QUALITY = "quality"
    MAX_QUALITY = "max_quality"
    BEST = "best"
    LOCAL = "local"
    CHEAP = "cheap"
    FAST = "fast"
    PRIVATE = "private"
    NAIVE = "naive"
    UNLIMITED_LOCAL = "unlimited_local"
    LOCAL_QUALITY = "local_quality"
    LOCAL_FAST = "local_fast"
    LOCAL_MAX = "local_max"
    QWEN = "qwen"
    MUSE = "muse"
    UNSLOTH = "unsloth"
    BUILD = "build"
    RESEARCH_MODE = "research"
    LEARN = "learn"
    EXPERIMENT = "experiment"
    DEBUG_MODE = "debug"


class UserIntent(str, Enum):
    ASKING = "asking"
    BUILDING = "building"
    DEBUGGING = "debugging"
    EXPLORING = "exploring"
    DECIDING = "deciding"
    LEARNING = "learning"
    VENTING = "venting"
    CREATING = "creating"
    RESEARCHING = "researching"


class CostBasis(str, Enum):
    ESTIMATED = "ESTIMATED"
    MEASURED = "MEASURED"
    UNKNOWN = "UNKNOWN"


class CodingWork(str, Enum):
    LOOKUP = "lookup"
    EXPLAIN = "explain"
    TINY_EDIT = "tiny_edit"
    SMALL_BUG = "small_bug"
    DEBUG = "debug"
    FEATURE = "feature"
    MULTI_FILE = "multi_file_feature"
    REFACTOR = "refactor"
    ARCHITECTURE = "architecture"
    AGENTIC = "agentic_project_work"


class BudgetPolicy(str, Enum):
    CHEAP = "cheap"
    BALANCED = "balanced"
    QUALITY = "quality"
    MAXIMUM_QUALITY = "maximum_quality"


class ControlLevel(str, Enum):
    MANUAL = "manual"
    SMART = "smart"
    AUTO = "auto"
    STRICT = "strict"


class ReviewLevel(str, Enum):
    DETERMINISTIC = "0"
    LOCAL = "1"
    CHEAP_CLOUD = "2"
    STRONG = "3"
    PREMIUM = "4"


class TaskPriority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class Language(str, Enum):
    EN = "en"
    DE = "de"


@dataclass
class PersonalityState:
    warmth: float = 0.72
    directness: float = 0.68
    humor: float = 0.38
    curiosity: float = 0.7
    skepticism: float = 0.48
    emotional_sensitivity: float = 0.62
    confidence: float = 0.64
    playfulness: float = 0.35
    formality: float = 0.28
    creativity: float = 0.55
    patience: float = 0.7
    technical_density: float = 0.5
    style_profile: str = "natural"

    def clamp(self) -> PersonalityState:
        values = {}
        for key, value in asdict(self).items():
            if isinstance(value, float):
                values[key] = max(0.0, min(1.0, value))
            else:
                values[key] = value
        return PersonalityState(**values)

    def blend(self, other: PersonalityState, weight: float = 0.55) -> PersonalityState:
        payload = {}
        for key in asdict(self):
            left = getattr(self, key)
            right = getattr(other, key)
            payload[key] = left * (1 - weight) + right * weight if isinstance(left, float) else right or left
        return PersonalityState(**payload).clamp()


@dataclass
class Intent:
    literal: str
    actual_goal: str
    underlying_concern: str
    desired_outcome: str
    constraints: list[str]
    language: Language
    formality: float
    technical_level: float
    desired_depth: float
    energy: float
    seriousness: float
    emotion_intensity: int = 0


@dataclass
class MemoryRecord:
    id: str
    layer: MemoryLayer
    key: str
    content: str
    importance: float
    stability: float
    future_usefulness: float
    specificity: float
    confidence: float
    sensitivity: float
    origin: str
    project_id: str | None = None
    locked: bool = False
    temporary: bool = False
    created_at: str = ""
    updated_at: str = ""
    last_used_at: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderHealth:
    available: bool
    latency_ms: float | None
    error_rate: float
    rate_limited: bool
    quota: str
    cost_class: str
    recent_success: bool
    detail: str = ""


@dataclass
class ModelDescriptor:
    id: str
    provider: str
    display_name: str
    capabilities: list[str]
    context: str = "UNKNOWN"
    free: bool | str = False
    latency_class: str = "UNKNOWN"


@dataclass
class NormalizedRequest:
    messages: list[dict[str, str]]
    model: str | None = None
    max_tokens: int = 1200
    temperature: float = 0.4
    stream: bool = False
    tools: list[dict[str, Any]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class NormalizedResponse:
    text: str
    model: str
    provider: str
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0.0
    finish_reason: str = "stop"
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass
class NormalizedChunk:
    text: str
    done: bool = False


@dataclass
class QualityScores:
    correctness: float
    relevance: float
    naturalness: float
    clarity: float
    context_usage: float
    personality_fit: float
    structure: float
    verbosity: float
    evidence_quality: float
    user_goal_alignment: float
    task_success: float = 0.0
    factuality: float = 0.0
    empathy: float = 0.0
    directness: float = 0.0

    def weighted(self, weights: dict[str, float]) -> float:
        mapping = asdict(self)
        total = 0.0
        weight_sum = 0.0
        for key, weight in weights.items():
            total += mapping.get(key, 0.0) * weight
            weight_sum += weight
        return total / weight_sum if weight_sum else 0.0


@dataclass
class Trace:
    intent: dict[str, Any]
    emotion: str
    stance: str
    memories: list[str]
    task_class: str
    task_mode: str
    complexity: str
    format_mode: str
    personality: dict[str, Any]
    provider: str
    model: str
    reasoning_level: str
    tools_used: list[str]
    response_style: str
    quality: dict[str, Any]
    rewrite_performed: bool
    rewrite_reasons: list[str]
    memory_updated: list[str]
    estimated_cost: str
    language: str
    research_depth: int
    confidence: float
    raw_draft: str = ""
    normalized_draft: str = ""
    communication_mode: str = ""
    response_length: str = ""
    emotion_intensity: int = 0
    already_good: bool = False
    stage_ms: dict[str, float] = field(default_factory=dict)
    cache_hit: str | None = None
    inference_path: str = "model"
    economy_mode: str = "smart"
    model_calls: int = 1
    paid_calls: int = 0
    free_calls: int = 0
    local_calls: int = 0
    expected_cost_eur: float = 0.0
    actual_cost_eur: float = 0.0
    estimated_cost_eur: float | None = None
    measured_cost_eur: float | None = None
    cost_basis: str = "UNKNOWN"
    tokens_in: int = 0
    cached_tokens: int = 0
    tokens_out: int = 0
    reasoning_tokens: int = 0
    quality_floor: float = 0.0
    coding_work: str = ""
    judged: bool = True
    communicated: bool = True
    memory_skipped: bool = False
    gate_reason: str = ""
    skills: list[str] = field(default_factory=list)
    prompt_version: str = "4.0"
    prompt_tokens_est: int = 0
    prompt_layers: list[str] = field(default_factory=list)
    prompt_dropped: list[str] = field(default_factory=list)
    prompt_conflicts: list[str] = field(default_factory=list)
    rejected_routes: list[str] = field(default_factory=list)
    error_attribution: str = "none"
    conversation_topic: str = ""
    quality_per_eur: float | None = None
    autonomy_level: str = "L1"
    explanation: dict[str, Any] = field(default_factory=dict)


@dataclass
class CommunicationResult:
    raw_draft: str
    normalized_draft: str
    final_response: str
    mode: str
    humor: str
    skipped_model_rewrite: bool
    reasons: list[str]
    already_good: bool
    preserved_code: bool
    asked_question: bool


@dataclass
class PipelineResult:
    text: str
    trace: Trace
    provider: str
    model: str
    latency_ms: float
    quality: QualityScores | None


class AIProvider(Protocol):
    id: str
    capabilities: list[str]

    def models(self) -> list[ModelDescriptor]:
        ...

    def generate(self, request: NormalizedRequest) -> NormalizedResponse:
        ...

    def stream(self, request: NormalizedRequest) -> Iterable[NormalizedChunk]:
        ...

    def health(self) -> ProviderHealth:
        ...


def clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def merge_state(base: PersonalityState, **updates: Any) -> PersonalityState:
    return replace(base, **updates).clamp()

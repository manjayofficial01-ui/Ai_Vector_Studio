"""Typed request/response schemas shared by all API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Capabilities(BaseModel):
    image_input: bool = True
    streaming: bool = False
    context_window: int = 32_000
    max_output_tokens: int = 30_000
    max_image_edge: int = 2048
    max_images: int = 1
    temperature: bool = True
    assistant_prefill: bool = False
    continuation: bool = False
    structured_output: bool = False
    seed: bool = False
    native_svg: bool = False
    mock: bool = False


class ProviderBase(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    type: Literal["mock", "openai-compatible", "native-svg", "custom-rest"]
    base_url: str | None = None
    model_id: str = ""
    api_key: str | None = Field(default=None, repr=False)
    api_key_env: str | None = None
    timeout_seconds: float | None = None
    system_prompt: str | None = None
    preprocessing_profile: Literal["reference", "square", "preserve-alpha", "custom"] = "reference"
    extra: dict[str, Any] = Field(default_factory=dict)
    capabilities: Capabilities | None = None


class ProviderCreate(ProviderBase):
    pass


class ProviderUpdate(BaseModel):
    name: str | None = None
    type: Literal["mock", "openai-compatible", "native-svg", "custom-rest"] | None = None
    base_url: str | None = None
    model_id: str | None = None
    api_key: str | None = Field(default=None, repr=False)
    api_key_env: str | None = None
    timeout_seconds: float | None = None
    system_prompt: str | None = None
    preprocessing_profile: Literal["reference", "square", "preserve-alpha", "custom"] | None = None
    extra: dict[str, Any] | None = None
    capabilities: Capabilities | None = None


class ProviderOut(ORMModel):
    id: str
    name: str
    type: str
    base_url: str | None
    model_id: str
    api_key_masked: str | None
    api_key_env: str | None = None
    timeout_seconds: float | None
    system_prompt: str | None
    preprocessing_profile: str
    extra: dict[str, Any]
    capabilities: Capabilities
    created_at: str
    updated_at: str


class ModelInfo(BaseModel):
    id: str
    name: str
    provider_id: str
    capabilities: Capabilities


class ProviderTestRequest(BaseModel):
    type: Literal["mock", "openai-compatible", "native-svg", "custom-rest"]
    base_url: str | None = None
    model_id: str = ""
    api_key: str | None = Field(default=None, repr=False)
    api_key_env: str | None = None
    timeout_seconds: float | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class ProviderTestResult(BaseModel):
    ok: bool
    message: str
    capabilities: Capabilities | None = None
    latency_ms: int | None = None


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class ProjectOut(ORMModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class ImageOut(ORMModel):
    id: str
    project_id: str
    filename: str
    mime: str
    size: int
    width: int
    height: int
    created_at: str


class TransformMetadata(BaseModel):
    profile: str
    original_width: int
    original_height: int
    processed_width: int
    processed_height: int
    scale: float
    offset_x: int
    offset_y: int
    feature_width: int
    feature_height: int
    orientation: str
    alpha_handling: str
    padding: list[int]


class PreprocessOut(BaseModel):
    image_id: str
    metadata: TransformMetadata
    preview_data_url: str


class GenerationSettings(BaseModel):
    mode: Literal["auto", "precision", "illustration", "photo", "custom"] = "auto"
    temperature: float | None = None
    max_output_tokens: int | None = None
    complexity: str | None = None
    detail_preservation: str | None = None
    color_simplification: bool | None = None
    text_preservation: bool | None = None
    semantic_grouping: bool | None = None
    background_treatment: str | None = None
    coordinate_precision: int | None = None
    continuation_limit: int | None = None
    auto_repair: bool = True
    scene_plan: bool = False
    high_resolution_detail: bool = False
    seed: int | None = None


class GenerationCreate(BaseModel):
    project_id: str
    image_id: str
    provider_id: str
    settings: GenerationSettings = Field(default_factory=GenerationSettings)


class ResumeRequest(BaseModel):
    last_valid_svg: str | None = None


class GenerationOut(ORMModel):
    id: str
    project_id: str
    image_id: str
    provider_id: str
    status: str
    mode: str
    take_count: int
    raw_output: str | None
    svg: str | None
    validation: dict[str, Any] | None
    error: str | None
    created_at: str
    updated_at: str


class GenerationEventOut(BaseModel):
    jobId: str
    seq: int
    type: str
    ts: str
    data: dict[str, Any]


class SceneObject(BaseModel):
    name: str
    kind: str
    bbox: list[float] = Field(default_factory=list)
    color: str | None = None
    notes: str | None = None


class ScenePlan(BaseModel):
    category: str
    canvas: dict[str, Any] = Field(default_factory=dict)
    objects: list[SceneObject] = Field(default_factory=list)
    background: str | None = None
    layer_order: list[str] = Field(default_factory=list)
    dominant_colors: list[str] = Field(default_factory=list)
    gradients: list[str] = Field(default_factory=list)
    text_content: list[str] = Field(default_factory=list)
    complexity: str = "moderate"
    uncertainties: list[str] = Field(default_factory=list)


class ValidateRequest(BaseModel):
    svg: str
    repair: bool = False


class Issue(BaseModel):
    severity: Literal["error", "warning"]
    code: str
    message: str
    line: int | None = None


class ValidationResult(BaseModel):
    valid: bool
    complete: bool
    sanitized_svg: str | None
    issues: list[Issue]
    stats: dict[str, Any] = Field(default_factory=dict)


class OptimizeRequest(BaseModel):
    svg: str
    preset: Literal["preserve", "balanced", "minimize"] = "balanced"


class OptimizeResult(BaseModel):
    svg: str
    original_bytes: int
    optimized_bytes: int
    changes: list[str] = Field(default_factory=list)


class CompareRequest(BaseModel):
    original_data_url: str
    rendered_data_url: str
    include_heatmap: bool = False


class CompareResult(BaseModel):
    metrics: dict[str, float]
    notes: list[str] = Field(default_factory=list)


class ExportRequest(BaseModel):
    svg: str
    format: Literal["svg", "svg-browser", "svg-editor", "svg-compact", "raw", "project"]
    project: dict[str, Any] | None = None


class ExportResult(BaseModel):
    content: str
    mime: str
    filename: str

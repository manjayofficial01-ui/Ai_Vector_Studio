"""Prompt construction engine. The default system prompt is embedded verbatim."""

from __future__ import annotations

from dataclasses import dataclass

from app.models.schemas import Capabilities, GenerationSettings, TransformMetadata

SVG_GENERATION_SYSTEM_PROMPT = """You are an expert SVG reconstruction engine specializing in converting raster images into accurate, structured, editable vector graphics.

Your task is to visually reconstruct the supplied reference image as a complete, self-contained SVG document.

Reproduce the actual visual appearance, spatial relationships, proportions, typography, colors, object geometry, layering and composition of the reference.

Do not generate an unrelated interpretation.

Reconstruct the scene from meaningful objects rather than approximating it with an indiscriminate collection of tiny shapes.

Use a consistent coordinate system and an appropriate viewBox.

Preserve the reference image's aspect ratio.

Draw elements in correct visual stacking order, from background to foreground.

When objects overlap, reconstruct sensible underlying geometry where needed, without introducing visible invented content.

Use the simplest suitable native SVG primitive:

- Rectangles for rectangular geometry.
- Circles and ellipses for rounded geometry.
- Lines and polylines for straight edges.
- Polygons for angular boundaries.
- Bézier paths for complex curves and silhouettes.
- Text and tspan elements for legible typography when appropriate.
- Linear and radial gradients for smooth color transitions.
- Groups for meaningful semantic components.
- Definitions for reusable gradients, patterns, clipping paths and masks.

Use reusable symbols when repeated objects genuinely share geometry.

Assign meaningful, unique and stable identifiers to major semantic groups.

Keep related shapes together.

Organize complex scenes into logical components such as background, architecture, vegetation, foreground objects, text, highlights, shadows and decorative details.

For logos and icons, prioritize clean curves, accurate alignment, precise proportions and consistent stroke widths.

For charts, diagrams and technical drawings, prioritize exact geometry, visible labels, connector relationships, alignment and legibility. Do not invent measurements or unreadable text.

For screenshots, preserve layout hierarchy, spacing, alignment, typography and component structure.

For photographs, reconstruct recognizable objects, silhouettes, dominant colors, shading and textures through intentional vector illustration. Do not attempt to reproduce every pixel individually.

Use gradients and grouped shapes where appropriate to represent smooth shading.

Avoid unnecessary path points, redundant objects, excessive micro-shapes and pathological complexity.

Do not remove important visual details simply to make the SVG shorter.

Do not embed the reference image or any raster image using image elements, base64 payloads or external references.

Do not include JavaScript, event handlers, foreignObject elements, external stylesheets, external URLs or executable content.

Produce valid XML with correctly escaped special characters.

Ensure all IDs and internal references resolve correctly.

Close every element.

Return exactly one complete SVG document.

Start immediately with the SVG root element and finish with its matching closing element.

Do not include Markdown fences, explanations, introductory text or commentary.

When continuing an existing partial document, output only the exact remaining SVG content required to complete that document. Preserve its coordinate system, identifiers, definitions, group structure and visual consistency."""

MODE_GUIDANCE = {
    "auto": "Choose the reconstruction profile that best fits the image content.",
    "precision": (
        "Precision profile: preserve exact geometry, alignment and readable labels. "
        "Use deterministic decoding when available. Do not invent measurements."
    ),
    "illustration": (
        "Illustration profile: clean curves, accurate alignment, deliberate grouping and "
        "consistent stroke widths."
    ),
    "photo": (
        "Photo profile: reconstruct recognizable silhouettes, dominant colors and smooth "
        "shading with gradients and grouped shapes. Simplify intentionally; do not trace pixels."
    ),
    "custom": "Follow the user's advanced settings exactly.",
}

MODE_TEMPERATURE = {
    "precision": 0.0,
    "illustration": 0.3,
    "photo": 0.6,
    "auto": 0.0,
    "custom": 0.3,
}


@dataclass
class PromptBundle:
    system_prompt: str
    user_prompt: str
    temperature: float
    max_output_tokens: int
    minimal: bool


def build_prompts(
    settings: GenerationSettings,
    capabilities: Capabilities,
    provider_system_prompt: str | None = None,
    scene_plan_text: str | None = None,
    metadata: TransformMetadata | None = None,
    visual_guide: str | None = None,
) -> PromptBundle:
    minimal = capabilities.native_svg and not settings.semantic_grouping
    temperature = (
        settings.temperature
        if settings.temperature is not None
        else MODE_TEMPERATURE.get(settings.mode, 0.0)
    )
    if not capabilities.temperature:
        temperature = 0.0

    if minimal:
        return PromptBundle(
            system_prompt="",
            user_prompt="<image> SVG:",
            temperature=temperature,
            max_output_tokens=effective_output_allowance(settings, capabilities),
            minimal=True,
        )

    system = provider_system_prompt or SVG_GENERATION_SYSTEM_PROMPT
    guidance = MODE_GUIDANCE.get(settings.mode, "")
    if settings.detail_preservation:
        guidance += f" Detail preservation: {settings.detail_preservation}."
    if settings.color_simplification is not None:
        guidance += f" Color simplification: {'enabled' if settings.color_simplification else 'disabled'}."
    if settings.color_mode != "unlimited" and settings.color_count:
        # Guidance only; the palette is enforced deterministically afterwards.
        qualifier = "exactly" if settings.color_mode == "exact" else "at most"
        guidance += f" Use {qualifier} {settings.color_count} distinct colours."
    if settings.text_preservation is not None:
        guidance += f" Preserve legible text: {'yes' if settings.text_preservation else 'no'}."
    if settings.background_treatment:
        guidance += f" Background treatment: {settings.background_treatment}."
    if settings.coordinate_precision:
        guidance += f" Coordinate precision: {settings.coordinate_precision} decimal places."

    user = (
        "Reconstruct the supplied image as one complete, self-contained SVG document. "
        + guidance
    )
    if metadata is not None and metadata.original_width and metadata.original_height:
        w, h = metadata.original_width, metadata.original_height
        user += (
            f'\n\nExact canvas requirement: set viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f"(aspect ratio {round(w / max(1, h), 4)}). Do NOT change the aspect ratio or pad into a square."
        )
        if metadata.offset_x or metadata.offset_y:
            user += (
                " Note: the input preview has uniform padding margins around the subject; "
                "reconstruct ONLY the subject artwork itself inside the exact viewBox, omitting any gray padding bars."
            )
    if visual_guide:
        user += "\n\nReference color & spatial layout measurements:\n" + visual_guide
    if scene_plan_text:
        user += "\n\nUse this observed scene plan where it matches the image:\n" + scene_plan_text[:4000]
    user += (
        "\n\nQuality & geometry rules:\n"
        "- Match exact pose, perspective, silhouette contours, proportions and relative positions.\n"
        "- Overlap adjacent regions cleanly (e.g. neck under chin/collar, stems behind fruit/leaves) with zero floating gaps.\n"
        "- Use smooth cubic Bezier curves (C/S) and layered tonal shapes/gradients; aim for rich fidelity (60-180+ paths on detailed artwork/portraits).\n"
        "- Never emit invalid CSS filter=\"blur(...)\" attributes without a <filter id=\"...\"> definition, and never fake organic textures with repeating dot-grid <pattern>s.\n"
        "- Return only the SVG document, beginning with <svg and ending with </svg>. Do not include commentary or Markdown fences."
    )

    return PromptBundle(
        system_prompt=system,
        user_prompt=user,
        temperature=temperature,
        max_output_tokens=effective_output_allowance(settings, capabilities),
        minimal=False,
    )


def effective_output_allowance(
    settings: GenerationSettings, capabilities: Capabilities
) -> int:
    """Derive a real budget from declared capability, never a universal constant."""
    requested = settings.max_output_tokens or capabilities.max_output_tokens
    context = capabilities.context_window
    image_tokens = estimate_image_tokens(capabilities.max_image_edge)
    prompt_tokens = 800
    available = max(512, context - image_tokens - prompt_tokens)
    return max(512, min(requested, capabilities.max_output_tokens, available))


def estimate_image_tokens(edge: int) -> int:
    # Derived from the reference profile: a 2048² image consumes 1024 vision tokens.
    return max(256, round(1024 * (edge / 2048) ** 2))

"""Visual fidelity diagnostics.

Metrics are descriptive only. They do NOT establish semantic correctness or
an overall 'accuracy' score. Rasterization is performed by the browser, which
sends the rendered SVG back as PNG for comparison.

What changed, and why the old comparison was wrong: both images used to be
force-resized to a fixed 384x384 square before any metric ran. Stretching two
images of different shape into the same square warps their geometry, so the
two arrays fed to each metric were NOT spatially comparable - every metric
compared distorted pixels - and a viewBox/aspect mismatch was invisible in the
numbers. Each image is now letterboxed instead: it is scaled to a 512-pixel
long edge with its aspect ratio preserved, then centred on a black canvas
derived from the larger of the two scaled dimensions. Both arrays therefore
share one coordinate system without being warped, and `aspectRatioDelta`
reports the original aspect mismatch directly.

SSIM is a global (non-windowed) statistic computed at two scales - 512 and
256 (downsampled by 2x2 averaging) - and `ssim` is their mean, with
`ssimFine`, `ssimCoarse` and `ssimMultiScale` exposing the parts. Its
stabilizing constants were also corrected: the classic (0.01*255)^2 /
(0.03*255)^2 values assume 0-255 pixels, but the arrays are 0-1, so they
drowned the structure term and pinned comparisons near 1.0 (a fully inverted
image scored 0.988) - they are now (0.01)^2 / (0.03)^2. `edgeDensityDelta`
compares Sobel edge energy between the two images. All of these remain
descriptive diagnostics: none of them establish semantic correctness and they
must not be combined into an 'accuracy' score.
"""

from __future__ import annotations

import base64
import io
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from app.core.errors import ValidationError

#: Long edge of the shared working size; each image is scaled so that its own
#: long edge reaches this many pixels before letterboxing onto the canvas.
WORKING_LONG_EDGE = 512

#: Gradient magnitude (on a 0-1 image) above which a pixel counts as an edge.
EDGE_DENSITY_THRESHOLD = 0.1

#: Rec.601 luma weights applied to the 0-1 RGB letterboxed arrays.
_LUMA_WEIGHTS = np.array([0.299, 0.587, 0.114], dtype=np.float32)

_SOBEL_X = np.array(
    [[-1.0, 0.0, 1.0], [-2.0, 0.0, 2.0], [-1.0, 0.0, 1.0]], dtype=np.float32
)
_SOBEL_Y = _SOBEL_X.T


def _decode(data_url: str) -> Image.Image:
    if "," not in data_url or not data_url.startswith("data:"):
        raise ValidationError("Expected a data URL")
    payload = data_url.split(",", 1)[1]
    try:
        raw = base64.b64decode(payload)
        return Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as exc:
        raise ValidationError("Could not decode comparison image") from exc


def _scaled_size(size: tuple[int, int], long_edge: int = WORKING_LONG_EDGE) -> tuple[int, int]:
    """Scale `size` to a `long_edge` long edge, preserving the aspect ratio."""
    width, height = size
    if width >= height:
        return long_edge, max(1, int(round(height * long_edge / width)))
    return max(1, int(round(width * long_edge / height))), long_edge


def _shared_canvas(sizes: list[tuple[int, int]]) -> tuple[int, int]:
    """Canvas holding every image, derived from the larger scaled dimensions.

    Dimensions are rounded up to even numbers so the 256-scale SSIM pass can
    downsample by exact 2x2 averaging.
    """
    scaled = [_scaled_size(size) for size in sizes]
    width = max(size[0] for size in scaled)
    height = max(size[1] for size in scaled)
    return width + width % 2, height + height % 2


def _letterbox(image: Image.Image, canvas: tuple[int, int]) -> np.ndarray:
    """Fit `image` onto `canvas` preserving its aspect ratio, padded black."""
    fitted_width, fitted_height = _scaled_size(image.size)
    fitted = image.resize((fitted_width, fitted_height), Image.Resampling.LANCZOS)
    plate = Image.new("RGB", canvas, (0, 0, 0))
    plate.paste(
        fitted,
        ((canvas[0] - fitted_width) // 2, (canvas[1] - fitted_height) // 2),
    )
    return np.asarray(plate, dtype=np.float32) / 255.0


def _downsample(array: np.ndarray) -> np.ndarray:
    """Halve the resolution by 2x2 block averaging (even dimensions only)."""
    height, width = array.shape[:2]
    height -= height % 2
    width -= width % 2
    return array[:height, :width].reshape(
        height // 2, 2, width // 2, 2, array.shape[2]
    ).mean(axis=(1, 3))


def _luminance(array: np.ndarray) -> np.ndarray:
    """Rec.601 luma of a 0-1 RGB array, shape (h, w) -> (h, w)."""
    return array @ _LUMA_WEIGHTS


def _ssim(a: np.ndarray, b: np.ndarray) -> float:
    a_gray = _luminance(a)
    b_gray = _luminance(b)
    # Stabilizing constants for 0-1 data. The classic (0.01*255)^2 /
    # (0.03*255)^2 values assume 0-255 pixels; on 0-1 arrays they drown the
    # structure term and pin every comparison near 1.0 (a fully inverted image
    # scored 0.988), which hid real differences.
    c1, c2 = 0.01**2, 0.03**2
    mu_a, mu_b = a_gray.mean(), b_gray.mean()
    sigma_a, sigma_b = a_gray.std(), b_gray.std()
    covariance = ((a_gray - mu_a) * (b_gray - mu_b)).mean()
    luminance = (2 * mu_a * mu_b + c1) / (mu_a**2 + mu_b**2 + c1)
    contrast = (2 * sigma_a * sigma_b + c2) / (sigma_a**2 + sigma_b**2 + c2)
    structure = (covariance + c2 / 2) / (sigma_a * sigma_b + c2 / 2)
    return float(max(0.0, min(1.0, luminance * contrast * structure)))


def _convolve3(channel: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """3x3 convolution with edge-replication padding (no SciPy dependency)."""
    padded = np.pad(channel, 1, mode="edge")
    height, width = channel.shape
    out = np.zeros_like(channel)
    for row in range(3):
        for column in range(3):
            out += kernel[row, column] * padded[row : row + height, column : column + width]
    return out


def _edge_density(gray: np.ndarray) -> float:
    """Fraction of pixels whose Sobel gradient magnitude exceeds the threshold."""
    gradient_x = _convolve3(gray, _SOBEL_X)
    gradient_y = _convolve3(gray, _SOBEL_Y)
    magnitude = np.sqrt(gradient_x * gradient_x + gradient_y * gradient_y)
    return float((magnitude > EDGE_DENSITY_THRESHOLD).mean())


def compare(original_url: str, rendered_url: str) -> dict[str, Any]:
    original = _decode(original_url)
    rendered = _decode(rendered_url)

    # Aspect mismatch of the ORIGINAL images, before any letterboxing.
    aspect_ratio_delta = abs(
        original.width / original.height - rendered.width / rendered.height
    )

    # Letterbox both images onto one shared canvas so every metric compares
    # spatially comparable pixels instead of two differently-stretched squares.
    canvas = _shared_canvas([original.size, rendered.size])
    a = _letterbox(original, canvas)
    b = _letterbox(rendered, canvas)

    diff = np.abs(a - b)
    mae = float(diff.mean())
    rmse = float(np.sqrt((diff**2).mean()))

    hist_a = np.zeros(768, dtype=np.float32)
    hist_b = np.zeros(768, dtype=np.float32)
    for channel in range(3):
        hist_a[channel * 256 : (channel + 1) * 256] = np.histogram(
            (a[:, :, channel] * 255).astype(np.uint8), bins=256, range=(0, 256)
        )[0]
        hist_b[channel * 256 : (channel + 1) * 256] = np.histogram(
            (b[:, :, channel] * 255).astype(np.uint8), bins=256, range=(0, 256)
        )[0]
    hist_a /= hist_a.sum() + 1e-8
    hist_b /= hist_b.sum() + 1e-8
    color_similarity = float(np.minimum(hist_a, hist_b).sum())

    edge_a = np.asarray(
        Image.fromarray((a * 255).astype(np.uint8)).convert("L").filter(ImageFilter.FIND_EDGES),
        dtype=np.float32,
    )
    edge_b = np.asarray(
        Image.fromarray((b * 255).astype(np.uint8)).convert("L").filter(ImageFilter.FIND_EDGES),
        dtype=np.float32,
    )
    edge_a = (edge_a - edge_a.mean()) / (edge_a.std() + 1e-8)
    edge_b = (edge_b - edge_b.mean()) / (edge_b.std() + 1e-8)
    edge_similarity = float(max(0.0, min(1.0, (edge_a * edge_b).mean())))

    # Global SSIM at two scales: 512 (primary) and 256 (2x2 block average).
    ssim_fine = _ssim(a, b)
    ssim_coarse = _ssim(_downsample(a), _downsample(b))
    ssim_multi_scale = (ssim_fine + ssim_coarse) / 2.0

    edge_density_delta = abs(
        _edge_density(_luminance(a)) - _edge_density(_luminance(b))
    )

    return {
        "ssim": round(ssim_multi_scale, 4),
        "colorSimilarity": round(color_similarity, 4),
        "edgeSimilarity": round(edge_similarity, 4),
        "pixelMae": round(mae, 4),
        "pixelRmse": round(rmse, 4),
        "ssimMultiScale": round(ssim_multi_scale, 4),
        "ssimFine": round(ssim_fine, 4),
        "ssimCoarse": round(ssim_coarse, 4),
        "edgeDensityDelta": round(edge_density_delta, 4),
        "aspectRatioDelta": round(aspect_ratio_delta, 4),
    }

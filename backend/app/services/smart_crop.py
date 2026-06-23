"""
Smart cropping: figure out where the "center of interest" is so the 9:16
crop window follows the speaker instead of slicing them out of frame.

Two modes, controlled by `mode` in `compute_crop_plan`:
  - "static": single crop window, horizontally centered on the source frame.
    This is the recommended MVP default -- zero risk of jittery or wrong
    crops, costs ~0ms of compute, and is correct for the extremely common
    case of a single speaker sitting roughly centered (podcast/webcam setups).
  - "dynamic": samples frames across the clip, runs MediaPipe face detection
    on each sample, and tracks the smoothed horizontal center of the most
    confident face. Falls back to "static" automatically if no faces are
    found in enough samples (e.g. screen-recording/lecture-slides content
    where there's no face to track).

The output of either mode is a `CropPlan`, which the video processor turns
into an FFmpeg `crop` filter -- either a fixed `crop=w:h:x:y` or, for
dynamic mode, a `crop=w:h:'<expr>':y` where the expression is a piecewise
function of `t` built from the sampled keyframes.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

import cv2

logger = logging.getLogger(__name__)

_face_detector = None  # lazy singleton; loading MediaPipe's model has real startup cost


def _get_face_detector():
    global _face_detector
    if _face_detector is None:
        import mediapipe as mp

        _face_detector = mp.solutions.face_detection.FaceDetection(
            model_selection=1, min_detection_confidence=0.5
        )
    return _face_detector


@dataclass
class CropSample:
    t: float  # seconds into the clip
    center_x: int  # pixel x-coordinate of the detected face center, in source frame coords


@dataclass
class CropKeyframe:
    t: float  # seconds into the clip
    x: int  # final, clamped top-left x of the crop window at this time


@dataclass
class CropPlan:
    mode: str  # "static" or "dynamic"
    crop_w: int
    crop_h: int
    y: int
    x_static: int | None = None  # top-left x, used when mode == "static"
    keyframes: list[CropKeyframe] = field(default_factory=list)


def _target_crop_dimensions(src_w: int, src_h: int) -> tuple[int, int]:
    """Largest 9:16 window that fits inside the source frame."""
    target_w = int(src_h * 9 / 16)
    if target_w <= src_w:
        return target_w, src_h
    # Source is narrower than 9:16 already (e.g. a portrait clip) -- crop
    # height down to match a 9:16 window of the full width instead.
    target_h = int(src_w * 16 / 9)
    return src_w, min(target_h, src_h)


def _clamp_x(center_x: int, crop_w: int, src_w: int) -> int:
    x = center_x - crop_w // 2
    return max(0, min(x, src_w - crop_w))


def _detect_face_center_x(frame) -> int | None:
    try:
        detector = _get_face_detector()
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = detector.process(rgb)
    except Exception:
        # MediaPipe's API has shifted across versions and is a fairly heavy
        # native dependency; a detector failure should degrade to "no face
        # found here" (and the caller falls back to static crop) rather
        # than take down the whole render job.
        logger.warning("Face detection failed for this frame; treating as no-face.", exc_info=True)
        return None
    if not result.detections:
        return None

    h, w = frame.shape[:2]
    # If multiple faces, prefer the largest (closest/most prominent) one.
    best = max(
        result.detections,
        key=lambda d: d.location_data.relative_bounding_box.width
        * d.location_data.relative_bounding_box.height,
    )
    bbox = best.location_data.relative_bounding_box
    center_x_norm = bbox.xmin + bbox.width / 2
    return int(center_x_norm * w)


def _smooth(values: list[int], window: int = 3) -> list[int]:
    """Simple moving average to stop the crop window from jittering frame-to-frame."""
    if len(values) <= window:
        return values
    smoothed = []
    half = window // 2
    for i in range(len(values)):
        lo, hi = max(0, i - half), min(len(values), i + half + 1)
        smoothed.append(int(sum(values[lo:hi]) / (hi - lo)))
    return smoothed


def compute_crop_plan(
    video_path: Path,
    start: float,
    end: float,
    mode: str = "static",
    sample_interval_s: float = 0.5,
) -> CropPlan:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise IOError(f"Could not open video for crop analysis: {video_path}")

    src_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    src_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    crop_w, crop_h = _target_crop_dimensions(src_w, src_h)
    y = (src_h - crop_h) // 2  # vertically centered; only x moves to follow the speaker

    if mode != "dynamic":
        cap.release()
        return CropPlan(mode="static", crop_w=crop_w, crop_h=crop_h, y=y, x_static=(src_w - crop_w) // 2)
    # (dynamic path continues below)

    samples: list[CropSample] = []
    t = start
    while t < end:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, frame = cap.read()
        if ok:
            center_x = _detect_face_center_x(frame)
            if center_x is not None:
                samples.append(CropSample(t=round(t - start, 2), center_x=center_x))
        t += sample_interval_s
    cap.release()

    # Not enough face hits to build a reliable dynamic track -> fall back to static.
    min_required = max(2, int((end - start) / sample_interval_s * 0.4))
    if len(samples) < min_required:
        logger.info(
            "Dynamic crop: only %d/%d samples had a detectable face, falling back to static crop.",
            len(samples), int((end - start) / sample_interval_s),
        )
        return CropPlan(mode="static", crop_w=crop_w, crop_h=crop_h, y=y, x_static=(src_w - crop_w) // 2)

    smoothed_centers = _smooth([s.center_x for s in samples])
    keyframes = [
        CropKeyframe(t=s.t, x=_clamp_x(center, crop_w, src_w))
        for s, center in zip(samples, smoothed_centers)
    ]
    return CropPlan(mode="dynamic", crop_w=crop_w, crop_h=crop_h, y=y, keyframes=keyframes)


def crop_plan_to_ffmpeg_x_expr(plan: CropPlan) -> str:
    """
    Build the FFmpeg-eval `x` expression for the crop filter.
    Static mode returns a plain integer. Dynamic mode returns a nested
    if(lt(t,...)) chain that steps between sampled keyframe x positions
    over time (each keyframe.x is already a final, clamped top-left x).
    """
    if plan.mode == "static" or not plan.keyframes:
        return str(plan.x_static)

    expr = str(plan.keyframes[-1].x)
    for kf in reversed(plan.keyframes[:-1]):
        expr = f"if(lt(t,{kf.t}),{kf.x},{expr})"
    return expr

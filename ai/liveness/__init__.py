"""Passive liveness interfaces, video decoding/temporal evidence, active head-turn
challenge (weak, not PAD), and PAD metrics.

Note: No pretrained anti-spoofing weights are bundled or loaded by default until
commercial weight provenance is cleared by legal review (see docs/LIVENESS_RESEARCH.md).
"""

from ai.liveness.active_challenge import (
    ActiveChallengeConfig,
    ActiveChallengeResult,
    ChallengeStep,
    evaluate_active_challenge,
    generate_challenge,
    validate_challenge_sequence,
)
from ai.liveness.evaluation import compute_pad_metrics
from ai.liveness.temporal_analyzer import (
    FrameTemporalEvidence,
    ObservableTemporalMetrics,
    TemporalAnalysisConfig,
    TemporalEvidenceResult,
    TemporalLatencyBreakdown,
    analyze_video_temporal_evidence,
)
from ai.liveness.types import LivenessPrediction, PassiveLivenessBackend
from ai.liveness.video_decoder import (
    SampledVideoFrame,
    VideoMetadata,
    VideoSamplingConfig,
    VideoStreamSummary,
    iter_sampled_video_frames,
    validate_video_file,
)
from ai.liveness.video_sampler import FrameSampleResult, sample_frames_from_sequence

__all__ = [
    "ActiveChallengeConfig",
    "ActiveChallengeResult",
    "ChallengeStep",
    "FrameSampleResult",
    "FrameTemporalEvidence",
    "LivenessPrediction",
    "ObservableTemporalMetrics",
    "PassiveLivenessBackend",
    "SampledVideoFrame",
    "TemporalAnalysisConfig",
    "TemporalEvidenceResult",
    "TemporalLatencyBreakdown",
    "VideoMetadata",
    "VideoSamplingConfig",
    "VideoStreamSummary",
    "analyze_video_temporal_evidence",
    "evaluate_active_challenge",
    "generate_challenge",
    "compute_pad_metrics",
    "iter_sampled_video_frames",
    "sample_frames_from_sequence",
    "validate_challenge_sequence",
    "validate_video_file",
]

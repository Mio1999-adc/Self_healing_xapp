"""Explicit diagnosis output; unavailable tasks remain None."""
from dataclasses import dataclass,field
from typing import Optional,Any

@dataclass
class DiagnosisResult:
    anomaly_scores: Optional[dict] = None
    anomaly_predictions: Optional[dict] = None
    failure_predictions: Optional[dict] = None
    root_cause_scores: Optional[dict] = None
    ranked_candidates: Optional[list] = None
    confidence: Optional[dict] = None
    detection_timestamp: Optional[float] = None
    recommendations: Optional[dict] = None
    metadata: dict = field(default_factory=dict)

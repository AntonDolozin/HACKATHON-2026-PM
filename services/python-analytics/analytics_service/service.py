"""Fixed typed entry points; mock fixtures never masquerade as live inference."""
import json
import logging
import types
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from scripts import prediction

from .models import AnalysisData, AnalysisRequest, DiagnosisResult, StatisticsResult
from .settings import Settings, get_settings

logger = logging.getLogger(__name__)


def _contracts_dir() -> Path:
    """Locate contracts/examples from a source checkout; the container may not have it."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "contracts" / "examples"
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parents[1] / "contracts" / "examples"


CONTRACTS = _contracts_dir()
CASES = {"hidden_cause": "diagnosis-hidden-cause.json",
         "initial_confirmed": "diagnosis-initial-confirmed.json",
         "insufficient_data": "diagnosis-insufficient-data.json"}

try:
    # Statistics is owned by another component. A temporary breakage in that module
    # must not disable diagnosis, so the import is contained here.
    from scripts import statistics
except Exception:
    logger.warning(
        "scripts.statistics cannot be imported; /v1/statistics will return NOT_IMPLEMENTED. "
        "Diagnosis is unaffected."
    )
    statistics = types.ModuleType("scripts.statistics")

    def _unavailable(data):
        raise NotImplementedError("Statistics calculation is not implemented.")

    statistics.run = _unavailable


class Operation(Enum):
    STATISTICS = "statistics"
    PREDICTION = "prediction"


class ScriptService:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings if settings is not None else get_settings()
        self.mode = self.settings.mode

    def run(self, operation: Operation, data: AnalysisData) -> StatisticsResult | DiagnosisResult:
        model = StatisticsResult if operation is Operation.STATISTICS else DiagnosisResult
        if operation is Operation.STATISTICS:
            raw = statistics.run(data) if self.mode == "live" else self._mock(operation, data)
        elif operation is Operation.PREDICTION:
            if self.mode != "live":
                raw = self._mock(operation, data)
            else:
                observations = self._observations(data)
                raw = (prediction.run(data) if observations is None
                       else prediction.run(data, observations=observations))
        else:
            raise ValueError(f"Unsupported analysis operation: {operation!r}")
        result = model.model_validate(raw)
        self._check_references(result, data)
        return result

    @staticmethod
    def _observations(data: AnalysisData):
        """Use Anton's statistics when available; diagnosis still works without it."""
        try:
            result = statistics.run(data)
        except NotImplementedError:
            return None
        except Exception:  # Optional enrichment must not hide the deterministic diagnosis.
            logger.warning("Statistics failed; diagnosis will run without statistical observations",
                           exc_info=True)
            return None
        return result.observations if isinstance(result, StatisticsResult) else None

    @staticmethod
    def _read(name):
        return json.loads((CONTRACTS / name).read_text(encoding="utf-8"))

    def _canonical_sample(self):
        """Return the mock sample when it exists; a missing fixture is not a crash."""
        try:
            return AnalysisRequest.model_validate(self._read("request-vip-churn.json")).data
        except (OSError, ValueError):
            logger.info("Mock sample request-vip-churn.json is unavailable; using the demo fallback")
            return None

    def _mock(self, operation, data):
        canonical = self._canonical_sample()
        meta = {"mode": "mock", "llm": "stub", "generatedAt": datetime.now(timezone.utc)}
        if (canonical is not None
                and data.sources == canonical.sources and data.evidence == canonical.evidence
                and data.symptoms == canonical.symptoms and data.title == canonical.title
                and data.initial_hypothesis == canonical.initial_hypothesis):
            name = "statistics-vip-churn.json" if operation is Operation.STATISTICS else CASES[data.mock_case or "hidden_cause"]
            payload = self._read(name)
            payload.update(incidentId=data.incident_id, meta=meta)
            if operation is Operation.STATISTICS:
                payload["dataQuality"]["inputCount"] = sum(len(s.records) for s in data.sources)
                return StatisticsResult.model_validate(payload)
            return DiagnosisResult.model_validate(payload)
        if operation is Operation.STATISTICS:
            return StatisticsResult.model_validate({
                "incidentId": data.incident_id, "meta": meta,
                "dataQuality": {"inputCount": len(data.evidence) + sum(len(s.records) for s in data.sources),
                                "missingFields": ["live statistics implementation"]},
            })
        return DiagnosisResult.model_validate({
            "incidentId": data.incident_id, "status": "insufficient_data", "meta": meta,
            "explanation": "Demo mode: no analysis was performed for this input. Load the VIP churn sample or implement the live scripts.",
            "uncertainty": ["The LLM is a stub; this is not a calculated diagnosis."],
        })

    @staticmethod
    def _check_references(result, data):
        if result.incident_id != data.incident_id:
            raise ValueError("Result incidentId differs from request")
        known = {e.id for e in data.evidence} | {r.id for s in data.sources for r in s.records}
        source_ids = {source.id for source in data.sources}
        if isinstance(result, StatisticsResult):
            refs = [ref for item in [*result.observations, *result.timeline] for ref in item.evidence_ids]
            if any(source.id not in source_ids for source in result.sources):
                raise ValueError("Unknown source in statistics")
            if any(item.source_id is not None and item.source_id not in source_ids for item in result.timeline):
                raise ValueError("Unknown timeline source")
        else:
            refs = [ref for h in result.hypotheses for ref in [*h.supporting_evidence_ids, *h.contradicting_evidence_ids]]
            refs += [ref for step in result.evidence_chain for ref in step.evidence_ids]
        if set(refs) - known:
            raise ValueError("Result cites evidence absent from the input")

"""Validate upstream research responses before they reach the browser."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Payload(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)


class ModelSpec(Payload):
    label: str
    tau: dict[str, list[float] | None]
    thresholds: dict[str, dict[str, float]]
    recalibrated: dict | None = None


class ModelInfo(Payload):
    models: dict[str, ModelSpec]
    versions: dict[str, str]
    policy: str


class BatchMeta(Payload):
    n: int = Field(ge=1)
    n_stage2: int = Field(ge=0)
    ms_total: float = Field(ge=0)
    ms_per_email: float = Field(ge=0)


class BatchMetric(Payload):
    recall: float | None = Field(ge=0, le=1)
    fpr: float | None = Field(ge=0, le=1)
    mcc: float | None = Field(ge=-1, le=1)
    fp: int = Field(ge=0)
    fn: int = Field(ge=0)


class Evaluation(Payload):
    meta: BatchMeta
    zone_counts: dict[Literal["Legitimate", "Suspicious", "Malicious"], Annotated[int, Field(ge=0)]]
    metrics: dict[str, BatchMetric] | None = None
    n_labeled: int | None = Field(default=None, ge=0)
    n_pos: int | None = Field(default=None, ge=0)
    n_neg: int | None = Field(default=None, ge=0)
    predictions_csv: str = Field(min_length=1)

    @model_validator(mode="after")
    def consistent_counts(self):
        n = self.meta.n
        if self.meta.n_stage2 > n or sum(self.zone_counts.values()) != n:
            raise ValueError("Evaluation counts do not match the batch size")
        if self.n_labeled is not None and self.n_labeled > n:
            raise ValueError("Labeled count exceeds the batch size")
        if self.n_pos is not None or self.n_neg is not None:
            if self.n_pos is None or self.n_neg is None or self.n_pos + self.n_neg != self.n_labeled:
                raise ValueError("Class counts do not match the labeled count")
        for metric in (self.metrics or {}).values():
            if metric.fp + metric.fn > (self.n_labeled if self.n_labeled is not None else n):
                raise ValueError("Error counts exceed the labeled batch size")
            if self.n_pos is not None and (metric.fn > self.n_pos or metric.fp > self.n_neg):
                raise ValueError("Error counts exceed their class sizes")
        return self


class Statistic(Payload):
    mean: float | None
    sd: float | None
    reported: float | None
    match: bool | None = None


class ReproductionRow(Payload):
    model: str
    seeds: int = Field(ge=1)
    all_match: bool
    mcc: Statistic
    recall_main: Statistic = Field(alias="recall@1%")
    fpr_main: Statistic = Field(alias="fpr@1%")
    recall_strict: Statistic = Field(alias="recall@0.1%")


class SourceFile(Payload):
    name: str
    sha256: str


class Reproduction(Payload):
    task: str
    n_seeds: int = Field(ge=1)
    rows: list[ReproductionRow]
    files: list[SourceFile]

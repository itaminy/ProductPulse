from csv import DictWriter
from datetime import date
from io import StringIO
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import Field, TypeAdapter, model_validator

from analytics.experiment_statistics import sample_size
from analytics.experiments import Comparison, ExperimentResult, Trend, analyze
from backend.app.dependencies.database import DatabaseDependency
from backend.app.exceptions.handlers import ApiError
from backend.app.schemas.filters import StrictQuery


router = APIRouter(prefix="/experiments", tags=["Experiments"])


class AnalysisFilters(StrictQuery):
    as_of: date | None = None
    horizon: int | None = Field(None, ge=1, le=90)
    alpha: float = Field(.05, ge=.001, le=.25)


class SizeInputs(StrictQuery):
    baseline: float = Field(gt=0, lt=1)
    mde: float = Field(gt=0, le=10)
    mode: Literal["absolute", "relative"] = "absolute"
    alpha: float = Field(.05, ge=.001, le=.25)
    power: float = Field(.8, ge=.5, le=.999)
    ratio: float = Field(1, ge=.05, le=20)
    daily: float | None = Field(None, ge=.01, le=1e9)

    @model_validator(mode="after")
    def check_range(self):
        if self.baseline + self.mde * (1 if self.mode == "absolute" else self.baseline) >= 1:
            raise ValueError("Expected treatment conversion must be below 100%.")
        return self


class SizeResult(StrictQuery):
    treatment: float
    control: int
    treated: int
    total: int
    recruitment_days: int | None


class ExportFilters(AnalysisFilters):
    format: Literal["json", "csv"] = "json"


Filters = Annotated[AnalysisFilters, Query()]


def get_analysis(database, filters, code=None):
    with database.snapshot() as conn:
        rows = analyze(conn, code=code, **filters.model_dump(exclude={"format"}))
    if code is None:
        return rows
    if not rows:
        raise ApiError(404, "experiment_not_found", "Experiment unavailable at the analysis cutoff.")
    return rows[0]


@router.get("", response_model=list[ExperimentResult])
def experiment_list(filters: Filters, database: DatabaseDependency):
    return get_analysis(database, filters)


@router.get("/sample-size", response_model=SizeResult)
def calculate(inputs: Annotated[SizeInputs, Query()]):
    try:
        return sample_size(**inputs.model_dump())
    except ValueError as error:
        raise ApiError(422, "invalid_sample_size", str(error)) from None


@router.get("/{code}", response_model=ExperimentResult)
def experiment_detail(code: str, filters: Filters, database: DatabaseDependency):
    return get_analysis(database, filters, code)


@router.get("/{code}/trend", response_model=list[Trend])
def experiment_trend(code: str, filters: Filters, database: DatabaseDependency):
    return get_analysis(database, filters, code)["trends"]


@router.get("/{code}/quality", response_model=ExperimentResult)
def experiment_quality(code: str, filters: Filters, database: DatabaseDependency):
    return get_analysis(database, filters, code)


@router.get("/{code}/export", responses={200: {"model": ExperimentResult, "content": {
    "text/csv": {"schema": {"type": "string"}},
}}})
def experiment_export(code: str, filters: Annotated[ExportFilters, Query()], database: DatabaseDependency):
    result = get_analysis(database, filters, code)
    format = filters.format
    # The stored code is data. Use a fixed known-safe attachment basename.
    headers = {"Content-Disposition": f'attachment; filename="productpulse-experiment.{format}"'}
    if format == "json":
        return Response(TypeAdapter(ExperimentResult).dump_json(result), media_type="application/json", headers=headers)
    stream = StringIO(newline="")
    context = {key: result[key] for key in ("code", "as_of", "status", "horizon", "alpha", "srm_p",
                                          "srm_flag", "quality_issue", "provisional", "exploratory")}
    context["warnings"] = " | ".join(result["warnings"])
    writer = DictWriter(stream, fieldnames=[*context, *Comparison.__annotations__])
    writer.writeheader()
    for row in result["comparisons"] or [{}]:
        writer.writerow({key: "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
                         for key, value in {**context, **row}.items()})
    return Response(stream.getvalue(), media_type="text/csv", headers=headers)

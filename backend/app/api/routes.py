import json
from csv import DictWriter
from io import StringIO
from typing import Annotated, Literal, Union, get_args

from fastapi import APIRouter, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from pydantic import ValidationError

from analytics.reports import encode
from analytics.dashboards import CHURN_TREND, RETENTION_SUMMARY, WEEKDAY_ACTIVITY, ChurnPoint, RetentionSummary, WeekdayActivity
from analytics.retention import retention_parameters
from analytics.segmentation import SEGMENT_SUMMARY, SegmentSummary
from backend.app.dependencies.database import DatabaseDependency
from backend.app.exceptions.handlers import ApiError
from backend.app.schemas.filters import ChurnTrendFilters, Period, Population, QualityFilters, RetentionSummaryFilters, RunFilters, StrictQuery
from backend.app.schemas.monitoring import FilterOptions, QualityResponse, RunsResponse
from backend.app.schemas.responses import ErrorResponse, Report
from backend.app.services import monitoring
from backend.app.services.reports import COVERAGE, SPECS, report, validate_categories
from backend.app.api.experiments import router as experiments_router


ERRORS = {status: {"model": ErrorResponse} for status in (422, 500, 503, 504)}
router = APIRouter(prefix="/api/v1", responses=ERRORS)
router.include_router(experiments_router)
ReportName = Literal["overview", "activity", "funnels", "cohorts", "retention", "churn",
                     "revenue", "mrr", "acquisition", "segments", "rfm", "cash-trend", "plan-mix",
                     "subscription-activity", "cohort-ltv", "rfm-summary"]
ExportResponse = Union[tuple(spec.schema for spec in SPECS.values())]


def export_parameters():
    fields = {}
    for spec in SPECS.values():
        for name, field in spec.filters.model_json_schema()["properties"].items():
            schema = {key: value for key, value in field.items() if key not in ("default", "title")}
            choices = fields.setdefault(name, [])
            if schema not in choices:
                choices.append(schema)
    return [
        {"name": name, "in": "query", "required": False,
         "description": "Accepted only by reports that support this filter.",
         "schema": choices[0] if len(choices) == 1 else {"anyOf": choices}}
        for name, choices in sorted(fields.items())
    ]


def report_handler(spec):
    def endpoint(filters: Annotated[spec.filters, Query()], database: DatabaseDependency):
        with database.snapshot() as conn:
            return report(conn, spec, filters)
    return endpoint


for route_name, spec in SPECS.items():
    router.add_api_route(f"/{route_name}", report_handler(spec), methods=["GET"], response_model=spec.schema,
                         name=route_name, operation_id=route_name.replace("-", "_"), tags=["Analytics"])


@router.get("/etl/runs", response_model=RunsResponse, tags=["ETL"])
def runs(filters: Annotated[RunFilters, Query()], database: DatabaseDependency):
    with database.snapshot() as conn:
        return monitoring.runs(conn, filters)


@router.get("/segments/summary", response_model=Report[list[SegmentSummary], Population], tags=["Analytics"])
def segment_summary(filters: Annotated[Population, Query()], database: DatabaseDependency):
    """Return server-aggregated segment counts for a complete population, without paging members."""
    with database.snapshot() as conn:
        validate_categories(conn, filters)
        scope = filters.scope()
        data = SEGMENT_SUMMARY.run(conn, scope)
        complete = COVERAGE.run(conn, scope)[0]["complete"]
    return Report[list[SegmentSummary], Population](
        data=data, filters=filters.model_copy(update={"as_of_date": scope.as_of.date()}),
        as_of=scope.as_of, currency=None, complete=complete, units={"users": "users"},
        warnings=[] if complete else ["The requested snapshot is outside observed data."],
    )


def chart_report(database, filters, query, **parameters):
    with database.snapshot() as conn:
        validate_categories(conn, filters)
        scope = filters.scope()
        data = query.run(conn, scope, **parameters)
        has_coverage = COVERAGE.run(conn, scope)[0]["complete"]
    return dict(data=data, filters=filters.model_copy(update={"as_of_date": scope.as_of.date()}),
                as_of=scope.as_of, currency=getattr(filters, "currency", None), complete=has_coverage,
                units={}, warnings=[], pagination=None)


@router.get("/activity/weekdays", response_model=Report[list[WeekdayActivity], Period], tags=["Analytics"])
def activity_weekdays(filters: Annotated[Period, Query()], database: DatabaseDependency):
    return chart_report(database, filters, WEEKDAY_ACTIVITY)


@router.get("/retention/summary", response_model=Report[list[RetentionSummary], RetentionSummaryFilters], tags=["Analytics"])
def retention_summary(filters: Annotated[RetentionSummaryFilters, Query()], database: DatabaseDependency):
    return chart_report(database, filters, RETENTION_SUMMARY, **retention_parameters("classic", filters.split))


@router.get("/churn/trend", response_model=Report[list[ChurnPoint], ChurnTrendFilters], tags=["Analytics"])
def churn_trend(filters: Annotated[ChurnTrendFilters, Query()], database: DatabaseDependency):
    return chart_report(database, filters, CHURN_TREND, trend_grain=filters.grain)


@router.get("/data-quality", response_model=QualityResponse, tags=["ETL"],
            responses={404: {"model": ErrorResponse}})
def data_quality(filters: Annotated[QualityFilters, Query()], database: DatabaseDependency):
    with database.snapshot() as conn:
        return monitoring.quality(conn, filters)


@router.get("/filters", response_model=FilterOptions, tags=["Analytics"])
def filters(query: Annotated[StrictQuery, Query()], database: DatabaseDependency):
    with database.snapshot() as conn:
        return monitoring.filter_options(conn)


def csv_rows(name, data):
    if name == "overview":
        return [{"period": period, "start_date": data[period]["start_date"], "end_date": data[period]["end_date"],
                 "complete": data[period]["complete"], "cohort_end_date": data[period]["cohort_end_date"],
                 **data[period]["metrics"]} for period in ("current", "previous")] + [
            {"period": "relative_change", **data["relative_change"]}]
    return data if isinstance(data, list) else [data]


def csv_cell(value):
    if isinstance(value, list):
        return json.dumps(value, default=encode)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


@router.get("/export", response_class=Response, tags=["Analytics"],
            openapi_extra={"parameters": export_parameters()},
            responses={200: {"model": ExportResponse, "content": {"text/csv": {"schema": {"type": "string"}}}}})
def export_report(request: Request, report_name: Annotated[ReportName, Query(alias="report")],
                  format: Literal["csv", "json"], database: DatabaseDependency):
    """Download one report. Pass the same query fields as to the named endpoint."""
    spec = SPECS[report_name]
    values = {}
    for key, value in request.query_params.multi_items():
        if key in values:
            raise ApiError(422, "duplicate_parameter", "Query parameters may appear only once.")
        values[key] = value
    values.pop("report")
    values.pop("format")
    try:
        selected = spec.filters.model_validate(values)
    except ValidationError as error:
        raise RequestValidationError([{**item, "loc": ("query", *item["loc"])} for item in error.errors()]) from None
    with database.snapshot() as conn:
        result = report(conn, spec, selected)
    headers = {"Content-Disposition": f'attachment; filename="productpulse-{report_name}.{format}"'}
    if format == "json":
        return Response(result.model_dump_json(), media_type="application/json", headers=headers)
    rows = csv_rows(report_name, result.model_dump()["data"])
    columns = list(rows[0]) if rows else list(get_args(spec.data_type)[0].__annotations__)
    stream = StringIO(newline="")
    writer = DictWriter(stream, fieldnames=columns, lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: csv_cell(value) for key, value in row.items()})
    return Response(stream.getvalue(), media_type="text/csv", headers=headers)

"""Approved infrastructure catalog. The only source of modules and parameters a model may use."""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

REQUIRED_TAGS = ("team", "application", "environment", "cost_center")
ALLOWED_REGIONS = ("us-east-1", "us-west-2", "sa-east-1")
ENVIRONMENTS = ("dev", "staging", "prod")


class CatalogError(ValueError):
    """Unknown module or parameters outside the approved contract."""


class Context(BaseModel):
    """Trusted values taken from the platform, never from the model."""

    team: str
    application: str
    environment: Literal["dev", "staging", "prod"]
    region: Literal["us-east-1", "us-west-2", "sa-east-1"]
    cost_center: str

    @property
    def tags(self) -> dict[str, str]:
        return {
            "team": self.team,
            "application": self.application,
            "environment": self.environment,
            "cost_center": self.cost_center,
        }


class SQSParams(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,62}$")
    message_retention_days: int = Field(4, ge=1, le=14)
    dlq_retention_days: int = Field(14, ge=1, le=14)
    visibility_timeout_seconds: int = Field(30, ge=0, le=43200)
    max_receive_count: int = Field(5, ge=1, le=100)
    alarm_backlog_threshold: int = Field(1000, ge=1)


class S3Params(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
    versioning: bool = True
    encryption: Literal["AES256", "aws:kms"] = "AES256"
    lifecycle_expiration_days: int | None = Field(None, ge=1, le=3650)
    noncurrent_version_expiration_days: int = Field(90, ge=1, le=3650)


def snake(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _res(mod: str, rtype: str, rname: str, after: dict[str, Any]) -> dict[str, Any]:
    return {
        "address": f"{mod}.{rtype}.{rname}",
        "module_address": mod,
        "type": rtype,
        "name": rname,
        "change": {"actions": ["create"], "before": None, "after": after, "after_unknown": {}},
    }


def _sqs_plan(p: SQSParams, ctx: Context, mod: str) -> list[dict[str, Any]]:
    tags = ctx.tags
    redrive = json.dumps({"deadLetterTargetArn": "(known after apply)", "maxReceiveCount": p.max_receive_count})
    alarm = {"namespace": "AWS/SQS", "metric_name": "ApproximateNumberOfMessagesVisible", "tags": tags}
    return [
        _res(mod, "aws_sqs_queue", "dlq", {
            "name": f"{p.name}-dlq", "sqs_managed_sse_enabled": True,
            "message_retention_seconds": p.dlq_retention_days * 86400, "tags": tags}),
        _res(mod, "aws_sqs_queue", "this", {
            "name": p.name, "sqs_managed_sse_enabled": True,
            "message_retention_seconds": p.message_retention_days * 86400,
            "visibility_timeout_seconds": p.visibility_timeout_seconds,
            "redrive_policy": redrive, "tags": tags}),
        _res(mod, "aws_sqs_queue_redrive_allow_policy", "dlq", {}),
        _res(mod, "aws_cloudwatch_metric_alarm", "backlog",
             {**alarm, "alarm_name": f"{p.name}-backlog", "threshold": p.alarm_backlog_threshold}),
        _res(mod, "aws_cloudwatch_metric_alarm", "dlq_not_empty",
             {**alarm, "alarm_name": f"{p.name}-dlq-not-empty", "threshold": 0}),
    ]


def _s3_plan(p: S3Params, ctx: Context, mod: str) -> list[dict[str, Any]]:
    return [
        _res(mod, "aws_s3_bucket", "this", {"bucket": p.name, "tags": ctx.tags}),
        _res(mod, "aws_s3_bucket_ownership_controls", "this", {}),
        _res(mod, "aws_s3_bucket_public_access_block", "this", {
            "block_public_acls": True, "block_public_policy": True,
            "ignore_public_acls": True, "restrict_public_buckets": True}),
        _res(mod, "aws_s3_bucket_server_side_encryption_configuration", "this", {
            "rule": [{"apply_server_side_encryption_by_default": [{"sse_algorithm": p.encryption}]}]}),
        _res(mod, "aws_s3_bucket_versioning", "this", {
            "versioning_configuration": [{"status": "Enabled" if p.versioning else "Suspended"}]}),
        _res(mod, "aws_s3_bucket_policy", "tls_only", {}),
        _res(mod, "aws_s3_bucket_lifecycle_configuration", "this", {}),
    ]


@dataclass(frozen=True)
class ModuleSpec:
    id: str
    name: str
    version: str
    description: str
    resource_type: str
    source_dir: str
    criticality: Literal["low", "medium", "high"]
    params_model: type[BaseModel]
    security_rules: tuple[str, ...]
    docs: str
    examples: tuple[str, ...]
    planned_resources: Callable[[Any, Context, str], list[dict[str, Any]]]
    allowed_regions: tuple[str, ...] = ALLOWED_REGIONS
    required_tags: tuple[str, ...] = REQUIRED_TAGS

    def describe(self) -> dict[str, Any]:
        return {
            "id": self.id, "name": self.name, "version": self.version,
            "description": self.description, "resource_type": self.resource_type,
            "criticality": self.criticality, "allowed_regions": list(self.allowed_regions),
            "required_tags": list(self.required_tags),
            "security_rules": list(self.security_rules), "docs": self.docs,
            "examples": list(self.examples),
            "parameters": self.params_model.model_json_schema(),
        }


CATALOG: dict[str, ModuleSpec] = {
    m.id: m
    for m in (
        ModuleSpec(
            id="aws-sqs-queue", name="Amazon SQS queue with DLQ", version="1.0.0",
            description="Standard queue with dead-letter queue, SSE-SQS, redrive and alarms.",
            resource_type="aws_sqs_queue", source_dir="sqs", criticality="medium",
            params_model=SQSParams,
            security_rules=("encryption at rest (SSE-SQS)", "DLQ redrive restricted to main queue",
                            "mandatory tags", "approved regions only"),
            docs="infra/terraform/modules/sqs/README.md",
            examples=("examples/requests/sqs-payments.json",),
            planned_resources=_sqs_plan,
        ),
        ModuleSpec(
            id="aws-s3-bucket", name="Amazon S3 private bucket", version="1.0.0",
            description="Private bucket: public access blocked, SSE, versioning, TLS-only policy.",
            resource_type="aws_s3_bucket", source_dir="s3", criticality="medium",
            params_model=S3Params,
            security_rules=("public access block (all four)", "encryption at rest",
                            "TLS-only bucket policy", "mandatory tags", "approved regions only"),
            docs="infra/terraform/modules/s3/README.md",
            examples=("examples/requests/s3-artifacts.json",),
            planned_resources=_s3_plan,
        ),
    )
}


def get_module(module_id: str | None) -> ModuleSpec:
    if not module_id or module_id not in CATALOG:
        raise CatalogError(f"module {module_id!r} is not in the approved catalog")
    return CATALOG[module_id]


def validate_params(spec: ModuleSpec, raw: dict[str, Any]) -> BaseModel:
    try:
        return spec.params_model.model_validate(raw)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
        raise CatalogError(f"parameters rejected by {spec.id}: {problems}") from e


def planned_plan(spec: ModuleSpec, params: BaseModel, ctx: Context) -> dict[str, Any]:
    """Synthetic Terraform-plan-shaped JSON mirroring what the approved module creates.

    This is NOT a real `terraform show -json` output; it lets the same policies run on a preview.
    """
    mod = f"module.{snake(params.name)}"  # type: ignore[attr-defined]
    return {
        "format_version": "1.2",
        "cloudpilot_source": "synthetic-from-catalog",
        "resource_changes": spec.planned_resources(params, ctx, mod),
        "configuration": {
            "provider_config": {"aws": {"expressions": {"region": {"constant_value": ctx.region}}}}
        },
    }

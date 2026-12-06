import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app import catalog, terraform
from app.config import get_settings

CTX = catalog.Context(team="payments", application="payments-api", environment="dev", region="us-east-1", cost_center="cc-100")


def make(module_id, raw):
    spec = catalog.get_module(module_id)
    return spec, catalog.validate_params(spec, raw)


def test_unknown_module_is_rejected():
    with pytest.raises(catalog.CatalogError, match="not in the approved catalog"):
        catalog.get_module("aws-ec2-wizard")


def test_parameters_outside_contract_are_rejected():
    spec = catalog.get_module("aws-sqs-queue")
    with pytest.raises(catalog.CatalogError, match="force_destroy"):
        catalog.validate_params(spec, {"name": "q1", "force_destroy": True})


def test_bounds_are_enforced():
    spec = catalog.get_module("aws-sqs-queue")
    with pytest.raises(catalog.CatalogError, match="message_retention_days"):
        catalog.validate_params(spec, {"name": "orders", "message_retention_days": 30})


def test_secure_defaults_applied():
    _, p = make("aws-sqs-queue", {"name": "orders"})
    assert (p.message_retention_days, p.dlq_retention_days, p.max_receive_count) == (4, 14, 5)
    _, b = make("aws-s3-bucket", {"name": "orders-data"})
    assert b.versioning is True and b.encryption == "AES256"


def test_render_is_deterministic_and_complete():
    spec, p = make("aws-sqs-queue", {"name": "payments-queue", "message_retention_days": 14})
    a, b = terraform.render(spec, p, CTX), terraform.render(spec, p, CTX)
    assert a == b
    main = a["infra/terraform/stacks/payments-api/payments-queue/main.tf"]
    assert 'source = "../../../modules/sqs"' in main
    assert "message_retention_days     = 14" in main
    for tag in ("team", "application", "environment", "cost_center"):
        assert tag in main


def test_hcl_escapes_interpolation():
    assert terraform.hcl("a${b}") == '"a$${b}"'
    assert terraform.hcl('q"x') == '"q\\"x"'
    with pytest.raises(TypeError):
        terraform.hcl({"k": 1})


@pytest.mark.parametrize("module_id,raw", [("aws-sqs-queue", {"name": "payments-queue"}), ("aws-s3-bucket", {"name": "payments-artifacts"})])
def test_rendered_arguments_match_module_variables(module_id, raw):
    """Drift guard: the catalog contract and the Terraform module must declare the same variables."""
    spec, p = make(module_id, raw)
    tf = (get_settings().modules_dir / spec.source_dir / "variables.tf").read_text()
    declared = set(re.findall(r'^variable "(\w+)"', tf, re.M))
    rendered = {k for k, v in p.model_dump().items() if v is not None} | {"tags"}
    assert rendered <= declared
    required = {n for n in declared if re.search(rf'variable "{n}" \{{(?:(?!\n\}}).)*?\n\}}', tf, re.S) and "default" not in
                re.search(rf'variable "{n}" \{{(.*?)\n\}}', tf, re.S).group(1)}
    assert required <= rendered


@pytest.mark.skipif(shutil.which("terraform") is None, reason="terraform not installed")
@pytest.mark.parametrize("module_id,raw", [("aws-sqs-queue", {"name": "payments-queue"}), ("aws-s3-bucket", {"name": "payments-artifacts", "lifecycle_expiration_days": 30})])
def test_rendered_files_are_fmt_clean(tmp_path, module_id, raw):
    spec, p = make(module_id, raw)
    for path, content in terraform.render(spec, p, CTX).items():
        (tmp_path / Path(path).name).write_text(content)
    r = subprocess.run(["terraform", "fmt", "-check", "-diff", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_validate_reports_skipped_when_disabled():
    spec, p = make("aws-sqs-queue", {"name": "q1"})
    res = terraform.validate(terraform.render(spec, p, CTX), spec)
    assert res["status"] == "skipped"


def test_planned_plan_mirrors_module_security(tmp_path):
    spec, p = make("aws-s3-bucket", {"name": "payments-artifacts"})
    plan = catalog.planned_plan(spec, p, CTX)
    types = {r["type"] for r in plan["resource_changes"]}
    assert {"aws_s3_bucket_public_access_block", "aws_s3_bucket_server_side_encryption_configuration"} <= types
    assert plan["cloudpilot_source"] == "synthetic-from-catalog"


@pytest.mark.skipif(shutil.which("terraform") is None, reason="terraform not installed")
@pytest.mark.parametrize("module_id,raw", [("aws-sqs-queue", {"name": "payments-queue"}), ("aws-s3-bucket", {"name": "payments-artifacts"})])
def test_generated_stack_passes_real_terraform_validate(monkeypatch, module_id, raw):
    monkeypatch.setenv("TERRAFORM_VALIDATE", "true")
    get_settings.cache_clear()
    try:
        spec, p = make(module_id, raw)
        res = terraform.validate(terraform.render(spec, p, CTX), spec)
    finally:
        get_settings.cache_clear()
    assert res["status"] == "passed", res
    assert set(res["steps"]) == {"fmt", "init", "validate"}


@pytest.mark.skipif(shutil.which("terraform") is None, reason="terraform not installed")
def test_real_terraform_validate_catches_a_broken_stack(monkeypatch):
    monkeypatch.setenv("TERRAFORM_VALIDATE", "true")
    get_settings.cache_clear()
    try:
        spec, p = make("aws-sqs-queue", {"name": "payments-queue"})
        files = terraform.render(spec, p, CTX)
        k = next(k for k in files if k.endswith("main.tf"))
        files[k] = files[k].replace('"payments-queue"', '"Bad Name!"')  # violates the module's variable validation
        res = terraform.validate(files, spec)
    finally:
        get_settings.cache_clear()
    assert res["status"] == "failed" and "validate" in res["steps"]

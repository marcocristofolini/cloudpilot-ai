"""Deterministic Terraform rendering from approved modules, plus optional real validation."""

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.catalog import Context, ModuleSpec, snake
from app.config import get_settings
from app.observability import TERRAFORM_OPS, tracer

PROVIDERS_TF = """terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "%s"
}
"""


def hcl(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, str):
        s = json.dumps(value, ensure_ascii=False)
        return s.replace("${", "$${").replace("%{", "%%{")
    raise TypeError(f"unsupported HCL value: {type(value).__name__}")


def stack_dir(ctx: Context, params: BaseModel) -> str:
    return f"infra/terraform/stacks/{ctx.application}/{params.name}"  # type: ignore[attr-defined]


def render(spec: ModuleSpec, params: BaseModel, ctx: Context) -> dict[str, str]:
    """Return {relative path: content}. Output is `terraform fmt` clean by construction."""
    args = {k: v for k, v in params.model_dump().items() if v is not None}
    width = max(len(k) for k in args)
    lines = [f'module "{snake(params.name)}" {{',  # type: ignore[attr-defined]
             f'  source = "../../../modules/{spec.source_dir}"', ""]
    lines += [f"  {k.ljust(width)} = {hcl(v)}" for k, v in args.items()]
    lines += ["", "  tags = {"]
    tag_width = max(len(k) for k in ctx.tags)
    lines += [f"    {k.ljust(tag_width)} = {hcl(v)}" for k, v in sorted(ctx.tags.items())]
    lines += ["  }", "}", ""]
    base = stack_dir(ctx, params)
    return {f"{base}/main.tf": "\n".join(lines), f"{base}/providers.tf": PROVIDERS_TF % ctx.region}


def validate(files: dict[str, str], spec: ModuleSpec) -> dict[str, Any]:
    """Run terraform fmt/init/validate on the rendered stack when TERRAFORM_VALIDATE=true."""
    s = get_settings()
    if not s.terraform_validate:
        return {"status": "skipped", "reason": "TERRAFORM_VALIDATE is not enabled in this environment"}
    # shortcut: `terraform init` runs in a fresh temp dir on every call and re-downloads the AWS provider
    # (slow, needs network). Fine for an opt-in check; add a shared TF_PLUGIN_CACHE_DIR if it becomes routine.
    with tracer.start_as_current_span("terraform.validate"), tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "modules").mkdir()
        (root / "modules" / spec.source_dir).symlink_to((s.modules_dir / spec.source_dir).resolve())
        stack = root / "stack" / "x" / "y"
        stack.mkdir(parents=True)
        for rel, content in files.items():
            (stack / Path(rel).name).write_text(content)
        # stack/x/y -> ../../../modules resolves to <root>/modules
        results = {}
        for step, cmd in (
            ("fmt", ["fmt", "-check", "-diff"]),
            ("init", ["init", "-backend=false", "-input=false", "-no-color"]),
            ("validate", ["validate", "-no-color"]),
        ):
            try:
                proc = subprocess.run(  # noqa: S603
                    [s.terraform_bin, *cmd], cwd=stack, capture_output=True, text=True, timeout=180
                )
            except (OSError, subprocess.TimeoutExpired) as e:
                TERRAFORM_OPS.labels(step, "error").inc()
                return {"status": "unavailable", "reason": f"terraform {step}: {e}"}
            ok = proc.returncode == 0
            TERRAFORM_OPS.labels(step, "ok" if ok else "fail").inc()
            results[step] = "ok" if ok else (proc.stdout + proc.stderr)[-800:]
            if not ok:
                return {"status": "failed", "steps": results}
    return {"status": "passed", "steps": results}

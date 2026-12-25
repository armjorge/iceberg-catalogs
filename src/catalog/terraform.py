"""The only module that starts Terraform."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
INIT_DIR = REPO_ROOT / "infra" / "terraform" / "init"
DEPLOY_DIR = REPO_ROOT / "infra" / "terraform" / "deploy"


class TerraformError(RuntimeError):
    pass


def protected_buckets(errors: str) -> list[str]:
    """Buckets a refused plan would delete. Empty when the plan also failed for any other reason."""
    text = " ".join(re.sub("[│╷╵]", " ", errors).split())
    found = re.findall(r"Resource (\S+) has lifecycle\.prevent_destroy set", text)
    buckets = [address for address in found if address.startswith("aws_s3_bucket.")]
    return buckets if len(buckets) == text.count("Error: ") else []


class TerraformRunner:
    def __init__(
        self,
        *,
        workdir: Path,
        module_dir: Path,
        backend: dict[str, str] | None = None,
        variables: dict[str, Any] | None = None,
        endpoint_url: str | None = None,
        use_local_state: bool = False,
        profile: str | None = None,
        imports: dict[str, str] | None = None,
    ) -> None:
        self.workdir = workdir
        self.module_dir = module_dir
        self.backend = backend or {}
        self.variables = variables or {}
        self.endpoint_url = endpoint_url
        self.use_local_state = use_local_state
        self.profile = profile
        self.imports = imports or {}
        self.workdir.mkdir(parents=True, exist_ok=True)

    def init(self) -> None:
        self._sync_module()
        args = ["init", "-input=false", "-no-color", "-reconfigure"]
        if not self.use_local_state:
            for key, value in self.backend.items():
                args.append(f"-backend-config={key}={value}")
            if self.endpoint_url:
                args.extend(
                    [
                        f'-backend-config=endpoints={{s3="{self.endpoint_url}"}}',
                        "-backend-config=use_path_style=true",
                        "-backend-config=skip_credentials_validation=true",
                        "-backend-config=skip_requesting_account_id=true",
                        "-backend-config=skip_metadata_api_check=true",
                    ]
                )
        self._run(args)

    def state_list(self) -> set[str]:
        result = self._run(["state", "list"], check=False)
        if result.returncode != 0:
            if "No state file was found" in result.stderr:
                return set()
            raise TerraformError(result.stderr or "terraform state list failed")
        return set(result.stdout.split())

    def import_resource(self, address: str, resource_id: str) -> None:
        self._run(["import", "-input=false", "-no-color", *self._var_args(), address, resource_id])

    def plan(self, *, lock: bool = True, detailed_exitcode: bool = True) -> subprocess.CompletedProcess[str]:
        args = ["plan", "-input=false", "-no-color"]
        if not lock:
            args.append("-lock=false")
        if detailed_exitcode:
            args.append("-detailed-exitcode")
        args.extend(self._var_args())
        return self._run(args, check=False)

    def plan_json(self, *, lock: bool = False) -> dict[str, Any]:
        """Write a plan and return its JSON. Never applies."""
        plan_file = self.workdir / "check.tfplan"
        plan_file.unlink(missing_ok=True)
        args = ["plan", "-input=false", "-no-color", f"-out={plan_file}"]
        if not lock:
            args.append("-lock=false")
        args.extend(self._var_args())
        result = self._run(args, check=False)
        if result.returncode != 0:
            protected = protected_buckets(result.stderr)
            if not protected:
                raise TerraformError(result.stderr or result.stdout or "terraform plan failed")
            # prevent_destroy made Terraform refuse the plan. Say what it wanted to do instead of failing.
            actions = {"actions": ["delete", "create"]}
            return {"resource_changes": [{"address": address, "change": actions} for address in protected]}
        shown = self._run(["show", "-json", str(plan_file)])
        return json.loads(shown.stdout)

    def write_plan(self, *, lock: bool = True) -> tuple[Path, dict[str, Any]]:
        """Save the deploy plan. Apply must use this exact file."""
        plan_file = self.workdir / "deploy.tfplan"
        plan_file.unlink(missing_ok=True)
        args = ["plan", "-input=false", "-no-color", f"-out={plan_file}"]
        if not lock:
            args.append("-lock=false")
        args.extend(self._var_args())
        result = self._run(args, check=False)
        if result.returncode != 0:
            protected = protected_buckets(result.stderr)
            if not protected:
                raise TerraformError(result.stderr or result.stdout or "terraform plan failed")
            actions = {"actions": ["delete", "create"]}
            return plan_file, {"resource_changes": [{"address": address, "change": actions} for address in protected]}
        shown = self._run(["show", "-json", str(plan_file)])
        return plan_file, json.loads(shown.stdout)

    def apply(self) -> None:
        self._run(["apply", "-input=false", "-auto-approve", "-no-color", *self._var_args()])

    def apply_saved_plan(self, plan_file: Path) -> None:
        """Apply the plan that was saved. Do not plan again."""
        self._run(["apply", "-input=false", "-auto-approve", "-no-color", str(plan_file)])

    def recorded_objects(self) -> list:
        """What the state holds now. Used to tell if a failed apply changed anything."""
        text = self._run(["state", "pull"]).stdout
        return json.loads(text).get("resources", []) if text.strip() else []

    def output_json(self) -> dict[str, Any]:
        result = self._run(["show", "-json"], check=False)
        if result.returncode != 0 or not result.stdout.strip():
            return {}
        return json.loads(result.stdout)

    def _sync_module(self) -> None:
        for item in self.module_dir.iterdir():
            dest = self.workdir / item.name
            if item.name in {".terraform", "terraform.tfstate", "terraform.tfstate.backup"}:
                continue
            if item.is_dir():
                if dest.exists():
                    shutil.rmtree(dest)
                shutil.copytree(item, dest)
            else:
                shutil.copy2(item, dest)
        # The plan adopts these objects, so nothing is recorded before the plan is approved.
        adopted = self.workdir / "adopted_objects.tf"
        adopted.unlink(missing_ok=True)
        if self.imports:
            blocks = [f'import {{\n  to = {address}\n  id = "{name}"\n}}\n' for address, name in self.imports.items()]
            adopted.write_text("\n".join(blocks), encoding="utf-8")
        if self.use_local_state:
            override = self.workdir / "backend_override.tf"
            override.write_text('terraform {\n  backend "local" {}\n}\n', encoding="utf-8")
        if self.endpoint_url:
            self._write_endpoint_override()

    def _write_endpoint_override(self) -> None:
        endpoint = self.endpoint_url
        services = [
            "s3",
            "iam",
            "sts",
            "ssm",
            "sqs",
            "sns",
            "lambda",
            "ecr",
            "ecs",
            "ec2",
            "logs",
            "cloudwatch",
            "glue",
            "budgets",
        ]
        lines = [
            "provider \"aws\" {",
            "  region                      = var.region",
            "  skip_credentials_validation = true",
            "  skip_metadata_api_check     = true",
            "  skip_requesting_account_id  = true",
            "  s3_use_path_style           = true",
            "  endpoints {",
        ]
        for service in services:
            lines.append(f'    {service} = "{endpoint}"')
        lines.extend(["  }", "}", ""])
        (self.workdir / "endpoint_override.tf").write_text("\n".join(lines), encoding="utf-8")

    def _var_args(self) -> list[str]:
        args: list[str] = []
        for key, value in self.variables.items():
            args.extend(["-var", f"{key}={value}"])
        return args

    def _env(self) -> dict[str, str]:
        env = os.environ.copy()
        env["AWS_DEFAULT_REGION"] = "us-east-1"
        env["AWS_REGION"] = "us-east-1"
        if self.endpoint_url or os.environ.get("CATALOG_TEST") == "1":
            env["AWS_ACCESS_KEY_ID"] = "testing"
            env["AWS_SECRET_ACCESS_KEY"] = "testing"
            env["AWS_SESSION_TOKEN"] = "testing"
            env.pop("AWS_PROFILE", None)
            env.pop("AWS_DEFAULT_PROFILE", None)
            if self.endpoint_url:
                env["AWS_ENDPOINT_URL"] = self.endpoint_url
        elif self.profile:
            env["AWS_PROFILE"] = self.profile
        return env

    def _run(self, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        terraform = shutil.which("terraform")
        if not terraform:
            raise TerraformError("terraform is not installed")
        result = subprocess.run(
            [terraform, *args],
            cwd=self.workdir,
            env=self._env(),
            capture_output=True,
            text=True,
        )
        if check and result.returncode != 0:
            raise TerraformError(result.stderr or result.stdout or "terraform failed")
        return result

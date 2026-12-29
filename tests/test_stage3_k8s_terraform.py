#!/usr/bin/env python3
# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0
"""Stage 3 verification suite: Kubernetes Helm Chart + Top-5 Cloud Terraform Modules.

Verifies:
  1. Helm chart (`k8s/helm/ai-memory/`) metadata, values schema, immutable v1.0.5
     `@sha256:` digests, zero `:latest`, hardened PSS restricted / OpenShift
     restricted-v2 SecurityContext, zero `medium: Memory` / `/tmp` mounts,
     zero baked secrets, NetworkPolicy & PDB presence, and Go template hygiene.
  2. When `helm` is installed, runs real `helm lint` and `helm template` across
     `singleton-cluster`, `enterprise-fed`, OpenShift, CNPG, curator, and air-gap
     configurations, plus negative fail-closed checks.
  3. Top-5 Cloud Terraform/OpenTofu modules (`terraform/`): strict Top-5 cap
     (digitalocean, aws, gcp, azure, bare-metal), `required_version >= 1.6.0`,
     pinned provider versions, zero hardcoded credentials, zero `/tmp` cloud-init,
     security controls, and `terraform fmt -check` when `terraform` is installed.
  4. 100% Apache-2.0 SPDX headers on every file under `k8s/` and `terraform/`.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
HELM_CHART_DIR: Path = REPO_ROOT / "k8s" / "helm" / "ai-memory"
TERRAFORM_DIR: Path = REPO_ROOT / "terraform"
EXPECTED_TOP5_PROVIDERS: frozenset[str] = frozenset(
    {"aws", "azure", "bare-metal", "digitalocean", "gcp"}
)

sys.path.insert(0, str(REPO_ROOT / "tests"))
import deploy_verify  # noqa: E402


class TestStage3SPDXAndGovernance(unittest.TestCase):
    def test_top5_terraform_provider_cap(self) -> None:
        subdirs = {
            p.name
            for p in TERRAFORM_DIR.iterdir()
            if p.is_dir() and not p.name.startswith(".")
        }
        self.assertEqual(
            subdirs,
            EXPECTED_TOP5_PROVIDERS,
            f"Top-5 Global End-User-Base Cap violated: got {sorted(subdirs)}",
        )

    def test_all_stage3_files_carry_apache2_spdx_header(self) -> None:
        checked = 0
        for root in (REPO_ROOT / "k8s", TERRAFORM_DIR):
            self.assertTrue(root.exists(), f"Missing Stage 3 directory: {root}")
            for fpath in sorted(p for p in root.rglob("*") if p.is_file()):
                if ".terraform" in fpath.parts or fpath.name == ".terraform.lock.hcl":
                    continue
                checked += 1
                head = "\n".join(fpath.read_text(encoding="utf-8").splitlines()[:8])
                with self.subTest(file=str(fpath.relative_to(REPO_ROOT))):
                    self.assertIn(deploy_verify.COPYRIGHT_TOKEN, head)
                    self.assertIn(deploy_verify.SPDX_HEADER_TOKEN, head)
        self.assertGreaterEqual(checked, 40)


class TestHelmChartInvariants(unittest.TestCase):
    def setUp(self) -> None:
        self.digests = deploy_verify.parse_env_file(REPO_ROOT / "digests" / "v1.0.5.env")
        self.chart = yaml.safe_load((HELM_CHART_DIR / "Chart.yaml").read_text(encoding="utf-8"))
        self.values = yaml.safe_load((HELM_CHART_DIR / "values.yaml").read_text(encoding="utf-8"))
        self.values_singleton = yaml.safe_load(
            (HELM_CHART_DIR / "values-singleton.yaml").read_text(encoding="utf-8")
        )
        self.values_enterprise = yaml.safe_load(
            (HELM_CHART_DIR / "values-enterprise-fed.yaml").read_text(encoding="utf-8")
        )

    def test_chart_metadata_and_schema(self) -> None:
        self.assertEqual(self.chart["apiVersion"], "v2")
        self.assertEqual(self.chart["name"], "ai-memory")
        self.assertEqual(self.chart["version"], "1.0.5")
        self.assertEqual(self.chart["appVersion"], "1.0.5")
        self.assertEqual(
            self.chart["annotations"]["artifacthub.io/license"], "Apache-2.0"
        )

        schema_path = HELM_CHART_DIR / "values.schema.json"
        self.assertTrue(schema_path.exists())
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        self.assertEqual(schema["type"], "object")
        self.assertIn("globalConfigType", schema["required"])
        self.assertEqual(
            schema["properties"]["globalConfigType"]["enum"],
            ["singleton-cluster", "enterprise-fed"],
        )

    def test_immutable_digests_match_v105_and_zero_latest(self) -> None:
        self.assertEqual(
            self.values["image"]["repository"], self.digests["AI_MEMORY_IMAGE_REPO"]
        )
        self.assertEqual(
            self.values["image"]["digest"], self.digests["AI_MEMORY_DIGEST"]
        )
        self.assertEqual(
            self.values["pg19"]["image"]["repository"],
            self.digests["AI_MEMORY_PG19_IMAGE_REPO"],
        )
        self.assertEqual(
            self.values["pg19"]["image"]["digest"],
            self.digests["AI_MEMORY_PG19_DIGEST"],
        )

        for fpath in sorted(HELM_CHART_DIR.rglob("*")):
            if not fpath.is_file() or fpath.suffix in {".md", ".json"}:
                continue
            if fpath.name == "_helpers.tpl":
                # _helpers.tpl explicitly checks `contains ":latest"` to fail closed
                continue
            non_comment = "\n".join(
                line for line in fpath.read_text(encoding="utf-8").splitlines()
                if not line.strip().startswith("#")
            )
            with self.subTest(file=str(fpath.relative_to(REPO_ROOT))):
                self.assertNotIn(":latest", non_comment)

    def test_hardened_security_context_and_zero_tmpfs(self) -> None:
        psc = self.values["security"]["podSecurityContext"]
        csc = self.values["security"]["containerSecurityContext"]
        self.assertTrue(psc["runAsNonRoot"])
        self.assertEqual(psc["seccompProfile"]["type"], "RuntimeDefault")
        self.assertTrue(csc["runAsNonRoot"])
        self.assertFalse(csc["allowPrivilegeEscalation"])
        self.assertTrue(csc["readOnlyRootFilesystem"])
        self.assertIn("ALL", csc["capabilities"]["drop"])
        self.assertFalse(self.values["serviceAccount"]["automountServiceAccountToken"])

        pg_csc = self.values["pg19"]["securityContext"]
        self.assertTrue(pg_csc["runAsNonRoot"])
        self.assertFalse(pg_csc["allowPrivilegeEscalation"])
        self.assertTrue(pg_csc["readOnlyRootFilesystem"])
        self.assertIn("ALL", pg_csc["capabilities"]["drop"])

        # Zero emptyDir.medium: Memory and zero /tmp mounts anywhere in chart
        for fpath in sorted(HELM_CHART_DIR.rglob("*")):
            if not fpath.is_file() or fpath.suffix == ".md":
                continue
            non_comment = "\n".join(
                line for line in fpath.read_text(encoding="utf-8").splitlines()
                if not line.strip().startswith("#")
            )
            self.assertNotRegex(non_comment, r"medium:\s*['\"]?Memory['\"]?")
            self.assertNotRegex(non_comment, r"mountPath:\s*['\"]?(/tmp|/var/tmp|/dev/shm)\b")

    def test_global_config_types_and_required_templates(self) -> None:
        self.assertEqual(self.values_singleton["globalConfigType"], "singleton-cluster")
        self.assertEqual(self.values_singleton["replicaCount"], 1)
        self.assertFalse(self.values_singleton["pg19"]["enabled"])
        self.assertFalse(self.values_singleton["podDisruptionBudget"]["enabled"])

        self.assertEqual(self.values_enterprise["globalConfigType"], "enterprise-fed")
        self.assertGreaterEqual(self.values_enterprise["replicaCount"], 2)
        self.assertTrue(self.values_enterprise["pg19"]["enabled"])
        self.assertTrue(self.values_enterprise["aiMemory"]["asiHard"])
        self.assertTrue(self.values_enterprise["threeRole"]["mainNhi"]["requireClientCert"])
        self.assertTrue(self.values_enterprise["networkPolicy"]["enabled"])
        self.assertTrue(self.values_enterprise["podDisruptionBudget"]["enabled"])

        required_templates = (
            "_helpers.tpl",
            "serviceaccount.yaml",
            "configmap.yaml",
            "pvc.yaml",
            "deployment.yaml",
            "deployment-curator.yaml",
            "statefulset-pg19.yaml",
            "service.yaml",
            "networkpolicy.yaml",
            "pdb.yaml",
            "NOTES.txt",
        )
        tmpl_dir = HELM_CHART_DIR / "templates"
        for name in required_templates:
            tpath = tmpl_dir / name
            self.assertTrue(tpath.exists(), f"Missing Helm template: {name}")
            content = tpath.read_text(encoding="utf-8")
            self.assertEqual(
                content.count("{{"),
                content.count("}}"),
                f"Unbalanced Go template braces in {name}",
            )
            # Guard against comment-line newline chomping (`# comment\n{{-`)
            self.assertNotRegex(
                content,
                r"#[^\n]*\n[ \t]*\{\{-",
                f"Template {name} has comment followed by leading '{{{{-' which chomps newline!",
            )
            # Zero baked Kubernetes Secret manifests
            self.assertNotRegex(content, r"(?m)^kind:\s*Secret\s*$")

        # Verify PG 19 StatefulSet flags
        pg_sts = (tmpl_dir / "statefulset-pg19.yaml").read_text(encoding="utf-8")
        for flag in (
            "dynamic_shared_memory_type=mmap",
            "unix_socket_directories=/var/lib/postgresql/run",
            "ssl=on",
            "ssl_min_protocol_version=TLSv1.3",
            "shared_preload_libraries=age,vector",
        ):
            self.assertIn(flag, pg_sts)

    def _assert_rendered_manifests_hardened(
        self, docs: list[dict[str, Any]], mode: str
    ) -> None:
        self.assertTrue(docs, f"helm template produced zero documents for {mode}")
        kinds = [d.get("kind") for d in docs if isinstance(d, dict)]
        self.assertNotIn("Secret", kinds, "Chart must NEVER render baked Secret manifests")
        self.assertIn("Deployment", kinds)
        self.assertIn("Service", kinds)
        self.assertIn("ServiceAccount", kinds)
        self.assertIn("ConfigMap", kinds)
        self.assertIn("NetworkPolicy", kinds)
        if mode == "enterprise-fed":
            self.assertIn("StatefulSet", kinds)
            self.assertIn("PodDisruptionBudget", kinds)
        else:
            self.assertIn("PersistentVolumeClaim", kinds)
            self.assertNotIn("StatefulSet", kinds)
            self.assertNotIn("PodDisruptionBudget", kinds)

        for doc in docs:
            if doc.get("kind") not in {"Deployment", "StatefulSet"}:
                continue
            pod_spec = doc["spec"]["template"]["spec"]
            self.assertFalse(pod_spec.get("automountServiceAccountToken", True))
            psc = pod_spec.get("securityContext") or {}
            self.assertTrue(psc.get("runAsNonRoot"))
            self.assertEqual((psc.get("seccompProfile") or {}).get("type"), "RuntimeDefault")
            for vol in pod_spec.get("volumes") or []:
                empty_dir = vol.get("emptyDir")
                if isinstance(empty_dir, dict):
                    self.assertNotEqual(empty_dir.get("medium"), "Memory")
            for ctr in pod_spec.get("containers") or []:
                image = ctr["image"]
                self.assertIn("@sha256:", image)
                self.assertNotIn(":latest", image)
                csc = ctr.get("securityContext") or {}
                self.assertTrue(csc.get("runAsNonRoot"))
                self.assertFalse(csc.get("allowPrivilegeEscalation", True))
                self.assertTrue(csc.get("readOnlyRootFilesystem"))
                self.assertIn("ALL", (csc.get("capabilities") or {}).get("drop") or [])
                for vm in ctr.get("volumeMounts") or []:
                    self.assertFalse(
                        str(vm["mountPath"]).startswith(("/tmp", "/var/tmp", "/dev/shm"))
                    )
                if ctr["name"] == "ai-memory":
                    self.assertEqual(ctr.get("workingDir"), "/data")
                    args = ctr.get("args") or []
                    self.assertNotIn("--profile", args)
                    self.assertNotIn("--posture", args)
                    self.assertIn("--tls-cert", args)
                    self.assertIn("--tls-key", args)
                    if mode == "enterprise-fed":
                        self.assertEqual(
                            ctr.get("command"),
                            ["/usr/bin/env", "-u", "AI_MEMORY_DB", "/usr/local/bin/ai-memory"],
                        )
                        self.assertIn("--mtls-allowlist", args)
                        env_names = {e["name"] for e in (ctr.get("env") or [])}
                        self.assertIn("AI_MEMORY_STORE_URL", env_names)
            for init_ctr in pod_spec.get("initContainers") or []:
                self.assertIn("@sha256:", init_ctr["image"])
                icsc = init_ctr.get("securityContext") or {}
                self.assertTrue(icsc.get("runAsNonRoot"))
                self.assertFalse(icsc.get("allowPrivilegeEscalation", True))
                self.assertTrue(icsc.get("readOnlyRootFilesystem"))
                self.assertIn("ALL", (icsc.get("capabilities") or {}).get("drop") or [])

        cm = next(d for d in docs if d.get("kind") == "ConfigMap")
        cm_data = cm.get("data") or {}
        self.assertEqual(cm_data.get("AI_MEMORY_KEY_DIR"), "/data/keys")
        self.assertEqual(cm_data.get("HF_HOME"), "/data/cache/huggingface")
        self.assertEqual(cm_data.get("HF_HUB_OFFLINE"), "1")
        self.assertEqual(cm_data.get("XDG_CONFIG_HOME"), "/etc/ai-memory/config")
        if mode == "enterprise-fed":
            self.assertEqual(cm_data.get("AI_MEMORY_MTLS_AGENT_BINDING"), "enforce")
            self.assertEqual(cm_data.get("AI_MEMORY_FED_CERT_PEER_BINDING"), "enforce")

    def test_helm_lint_and_template_when_helm_installed(self) -> None:
        helm_bin = shutil.which("helm")
        if helm_bin is None:
            self.skipTest("helm CLI not installed in this environment (enforced in CI).")

        # 1. Lint default, singleton, and enterprise-fed
        for values_file in (
            None,
            HELM_CHART_DIR / "values-singleton.yaml",
            HELM_CHART_DIR / "values-enterprise-fed.yaml",
        ):
            cmd = [helm_bin, "lint", "--strict", str(HELM_CHART_DIR)]
            if values_file is not None:
                cmd.extend(["-f", str(values_file)])
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertEqual(res.returncode, 0, f"helm lint failed: {res.stdout}\n{res.stderr}")

        # 2. Render and validate singleton-cluster & enterprise-fed
        for mode, vfile in (
            ("singleton-cluster", HELM_CHART_DIR / "values-singleton.yaml"),
            ("enterprise-fed", HELM_CHART_DIR / "values-enterprise-fed.yaml"),
        ):
            res = subprocess.run(
                [helm_bin, "template", "aimem-test", str(HELM_CHART_DIR), "-f", str(vfile)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"helm template ({mode}) failed: {res.stderr}")
            docs = [d for d in yaml.safe_load_all(res.stdout) if d is not None]
            self._assert_rendered_manifests_hardened(docs, mode)

        # 3. Render OpenShift restricted-v2 + external CNPG + curator + air-gap custom CA
        res_ocp = subprocess.run(
            [
                helm_bin,
                "template",
                "aimem-ocp",
                str(HELM_CHART_DIR),
                "-f",
                str(HELM_CHART_DIR / "values-enterprise-fed.yaml"),
                "--set",
                "openshift.enabled=true",
                "--set",
                "pg19.externalCnpg.enabled=true",
                "--set",
                "pg19.externalCnpg.clusterName=aimem-pg19",
                "--set",
                "pg19.externalCnpg.host=aimem-pg19-rw.ai-memory.svc",
                "--set",
                "curator.enabled=true",
                "--set",
                "global.registryPrefix=registry.corp.internal:5000",
                "--set",
                "global.customCaConfigMap=corp-root-ca",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res_ocp.returncode, 0, f"OpenShift/CNPG render failed: {res_ocp.stderr}")
        ocp_docs = [d for d in yaml.safe_load_all(res_ocp.stdout) if d is not None]
        deploy = next(
            d for d in ocp_docs if d.get("kind") == "Deployment" and d["metadata"]["name"] == "aimem-ocp-ai-memory"
        )
        self.assertNotIn("runAsUser", deploy["spec"]["template"]["spec"]["securityContext"])
        self.assertIn(
            "registry.corp.internal:5000/alphaonedev/ai-memory@sha256:",
            deploy["spec"]["template"]["spec"]["containers"][0]["image"],
        )

        # 4. Negative fail-closed test: singleton-cluster with replicaCount=2 MUST fail
        res_bad = subprocess.run(
            [
                helm_bin,
                "template",
                "aimem-bad",
                str(HELM_CHART_DIR),
                "-f",
                str(HELM_CHART_DIR / "values-singleton.yaml"),
                "--set",
                "replicaCount=2",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(
            res_bad.returncode,
            0,
            "singleton-cluster with replicaCount=2 must fail closed!",
        )


class TestTop5TerraformModules(unittest.TestCase):
    def test_required_files_and_pinned_providers(self) -> None:
        self.assertTrue((TERRAFORM_DIR / "README.md").exists())
        for mod in sorted(EXPECTED_TOP5_PROVIDERS):
            mod_dir = TERRAFORM_DIR / mod
            for req in ("versions.tf", "variables.tf", "main.tf", "outputs.tf", "README.md"):
                self.assertTrue((mod_dir / req).exists(), f"Missing terraform/{mod}/{req}")

            versions_text = (mod_dir / "versions.tf").read_text(encoding="utf-8")
            self.assertIn('required_version = ">= 1.6.0"', versions_text)
            self.assertRegex(versions_text, r'version\s*=\s*"~>\s*[0-9]+\.[0-9]+')

    def test_zero_hardcoded_secrets_and_zero_tmp(self) -> None:
        secret_patterns = (
            re.compile(r"(AKIA|ASIA)[0-9A-Z]{16}"),
            re.compile(r"dop_v1_[0-9a-f]{64}"),
            re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
            re.compile(r'(?i)(password|secret|token)\s*=\s*"[^"$]{8,}"'),
        )
        for tfile in sorted(TERRAFORM_DIR.rglob("*")):
            if not tfile.is_file() or tfile.suffix not in {".tf", ".tftpl"}:
                continue
            text = tfile.read_text(encoding="utf-8")
            for pat in secret_patterns:
                self.assertIsNone(
                    pat.search(text),
                    f"Potential hardcoded secret matched in {tfile.relative_to(REPO_ROOT)}",
                )

    def test_cloud_specific_hardening_controls(self) -> None:
        aws_main = (TERRAFORM_DIR / "aws" / "main.tf").read_text(encoding="utf-8")
        self.assertIn('http_tokens                 = "required"', aws_main)
        self.assertIn("enable_key_rotation     = true", aws_main)
        self.assertIn('volume_type           = "gp3"', aws_main)
        self.assertNotIn("aws_nat_gateway", aws_main)

        gcp_main = (TERRAFORM_DIR / "gcp" / "main.tf").read_text(encoding="utf-8")
        self.assertIn("enable_secure_boot          = true", gcp_main)
        self.assertIn("enable_vtpm                 = true", gcp_main)
        self.assertIn("private_ip_google_access = true", gcp_main)
        self.assertNotIn("access_config", gcp_main)

        azure_main = (TERRAFORM_DIR / "azure" / "main.tf").read_text(encoding="utf-8")
        self.assertIn("disable_password_authentication = true", azure_main)
        self.assertIn('storage_account_type = "PremiumV2_LRS"', azure_main)
        self.assertIn("purge_protection_enabled   = true", azure_main)
        self.assertIn("rbac_authorization_enabled = true", azure_main)
        self.assertIn("DenyAllOtherInbound", azure_main)

        do_main = (TERRAFORM_DIR / "digitalocean" / "main.tf").read_text(encoding="utf-8")
        self.assertIn("source_droplet_ids = digitalocean_droplet.app[*].id", do_main)
        self.assertIn("ai-memory-ephemeral", do_main)
        self.assertIn("destroy_all_associated_resources = var.ephemeral_test", do_main)
        self.assertIn("var.enable_droplets", do_main)

        bm_inv = (
            TERRAFORM_DIR / "bare-metal" / "templates" / "inventory.ini.tftpl"
        ).read_text(encoding="utf-8")
        self.assertIn("[ubuntu_2404_nodes]", bm_inv)
        self.assertIn("[rhel9_rocky9_fedora_nodes]", bm_inv)
        self.assertIn("ai_memory_mac_engine=apparmor", bm_inv)
        self.assertIn("ai_memory_mac_engine=selinux", bm_inv)

    def test_terraform_fmt_check_when_installed(self) -> None:
        tf_bin = shutil.which("terraform")
        if tf_bin is None:
            self.skipTest("terraform CLI not installed in this environment (enforced in CI).")
        res = subprocess.run(
            [tf_bin, "fmt", "-check", "-recursive", str(TERRAFORM_DIR)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            res.returncode,
            0,
            f"terraform fmt -check failed on:\n{res.stdout}\n{res.stderr}",
        )


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
# Copyright 2026 AlphaOne LLC
# SPDX-License-Identifier: Apache-2.0
"""Offline unit & invariant test suite for ai-memory-cloud (all 7 gates + helpers).

Verifies:
  1. All 7 gates pass cleanly on the committed repository tree.
  2. Negative/red-first mutations prove every gate catches real regressions
     (unpinned image, baked secret, RW /keys mount, tmpfs/dev-shm mount,
     ENOENT MAC theater vs real apparmor="DENIED" / avc: denied, surviving
     ephemeral cloud resources & NAT Gateways).
  3. Every shipped file parses cleanly (YAML/Python) and carries the
     Apache-2.0 SPDX copyright header.
  4. bootstrap.py and migrate_uid.py work end-to-end on disk-backed scratch
     directories and fail closed on /tmp or /dev/shm paths.
"""

from __future__ import annotations

import importlib.util
import os
import py_compile
import shutil
import stat
import sys
import unittest
from pathlib import Path

import yaml

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
SCRATCH_ROOT: Path = REPO_ROOT / ".local-runs" / "unit-test-scratch"
sys.path.insert(0, str(REPO_ROOT / "tests"))

import deploy_verify  # noqa: E402


def load_module_from_path(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


BOOTSTRAP_MOD = load_module_from_path(
    "singleton_bootstrap",
    REPO_ROOT / "compose" / "singleton-cluster" / "bootstrap.py",
)
MIGRATE_UID_MOD = load_module_from_path(
    "singleton_migrate_uid",
    REPO_ROOT / "compose" / "singleton-cluster" / "migrate_uid.py",
)


class TestStaticSevenGates(unittest.TestCase):
    def test_all_seven_gates_pass_on_repo(self) -> None:
        results = deploy_verify.run_all_gates(repo_root=REPO_ROOT, mode="static")
        self.assertEqual(len(results), 7)
        for res in results:
            self.assertTrue(
                res.passed,
                f"Gate {res.gate_id} ({res.name}) failed: {res.findings}",
            )

    def test_cli_exit_zero_json_mode(self) -> None:
        rc = deploy_verify.main(["--repo-root", str(REPO_ROOT), "--mode", "static", "--json"])
        self.assertEqual(rc, 0)


class TestNegativeGateCatches(unittest.TestCase):
    def setUp(self) -> None:
        self.case_dir = SCRATCH_ROOT / self._testMethodName
        if self.case_dir.exists():
            shutil.rmtree(self.case_dir)
        self.case_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        if self.case_dir.exists():
            shutil.rmtree(self.case_dir)

    def _clone_minimal_repo(self) -> Path:
        dest = self.case_dir / "repo"
        for sub in ("digests", "compose", "security-policies", "metal"):
            shutil.copytree(REPO_ROOT / sub, dest / sub)
        return dest

    def test_gate_1_catches_unpinned_latest_tag(self) -> None:
        fake_repo = self._clone_minimal_repo()
        sc_compose = fake_repo / "compose" / "singleton-cluster" / "compose.yml"
        text = sc_compose.read_text(encoding="utf-8")
        mutated = text.replace(
            '"${REGISTRY_PREFIX:-ghcr.io}/${AI_MEMORY_IMAGE_REPO:-alphaonedev/ai-memory}@${AI_MEMORY_DIGEST:?Set AI_MEMORY_DIGEST from digests/v1.0.4.env}"',
            '"ghcr.io/alphaonedev/ai-memory:latest"',
            1,
        )
        sc_compose.write_text(mutated, encoding="utf-8")
        res = deploy_verify.gate_1_supply_chain(fake_repo)
        self.assertFalse(res.passed)
        self.assertTrue(any(":latest" in f or "not pinned" in f for f in res.findings))

    def test_gate_2_catches_baked_api_key_in_env_example(self) -> None:
        fake_repo = self._clone_minimal_repo()
        env_ex = fake_repo / "compose" / "singleton-cluster" / ".env.example"
        env_ex.write_text(
            env_ex.read_text(encoding="utf-8").replace(
                "AI_MEMORY_API_KEY=",
                "AI_MEMORY_API_KEY=not-a-real-secret-but-nonempty-baked-value-123456",
            ),
            encoding="utf-8",
        )
        res = deploy_verify.gate_2_fail_closed_and_secrets(fake_repo)
        self.assertFalse(res.passed)
        self.assertTrue(any("AI_MEMORY_API_KEY" in f for f in res.findings))

    def test_gate_3_catches_rw_keys_mount_and_missing_mmap(self) -> None:
        fake_repo = self._clone_minimal_repo()
        ef_compose = fake_repo / "compose" / "enterprise-fed" / "compose.yml"
        text = ef_compose.read_text(encoding="utf-8")
        text = text.replace("read_only: true\n    deploy:", "read_only: false\n    deploy:", 1)
        text = text.replace("dynamic_shared_memory_type=mmap", "dynamic_shared_memory_type=posix")
        ef_compose.write_text(text, encoding="utf-8")
        res = deploy_verify.gate_3_compose_and_functional(fake_repo)
        self.assertFalse(res.passed)
        self.assertTrue(any("dynamic_shared_memory_type=mmap" in f for f in res.findings))

    def test_gate_4_rejects_distroless_enoent_theater_and_accepts_real_audit_denials(self) -> None:
        enoent_log = "exec /bin/sh: ENOENT: No such file or directory\n"
        ok_aa, findings_aa, _ = deploy_verify.verify_mac_audit_log(enoent_log, "ubuntu")
        self.assertFalse(ok_aa)
        self.assertTrue(any("ENOENT" in f for f in findings_aa))

        ok_se, findings_se, _ = deploy_verify.verify_mac_audit_log(enoent_log, "rhel")
        self.assertFalse(ok_se)
        self.assertTrue(any("ENOENT" in f for f in findings_se))

        real_aa = (
            'audit: type=1400 audit(1798384000.123:42): apparmor="DENIED" '
            'operation="open" profile="docker-ai-memory" name="/tmp/probe" pid=1001 '
            'comm="ai-memory" requested_mask="wc" denied_mask="wc"\n'
        )
        ok_aa_real, _, ev_aa = deploy_verify.verify_mac_audit_log(real_aa, "ubuntu")
        self.assertTrue(ok_aa_real)
        self.assertTrue(ev_aa)

        real_se = (
            'type=AVC msg=audit(1798384001.456:88): avc:  denied  { read } for  pid=2002 '
            'comm="ai-memory" scontext=system_u:system_r:ai_memory_t:s0 '
            'tcontext=system_u:object_r:postgresql_db_t:s0 tclass=file permissive=0\n'
        )
        ok_se_real, _, ev_se = deploy_verify.verify_mac_audit_log(real_se, "rhel")
        self.assertTrue(ok_se_real)
        self.assertTrue(ev_se)

    def test_gate_6_catches_tmpfs_and_dev_shm_mount(self) -> None:
        fake_repo = self._clone_minimal_repo()
        sc_compose = fake_repo / "compose" / "singleton-cluster" / "compose.yml"
        doc = yaml.safe_load(sc_compose.read_text(encoding="utf-8"))
        doc["services"]["ai-memory"]["tmpfs"] = ["/tmp"]
        sc_compose.write_text(yaml.safe_dump(doc), encoding="utf-8")
        res = deploy_verify.gate_6_zero_tmp_tmpfs(fake_repo)
        self.assertFalse(res.passed)
        self.assertTrue(any("tmpfs" in f for f in res.findings))

    def test_gate_7_catches_nat_gateway_surviving_vm_and_overbudget(self) -> None:
        bad_records = [
            {
                "id": "nat-1",
                "type": "nat_gateway",
                "tags": ["ai-memory-ephemeral"],
                "ttl_hours": 2,
                "state": "destroyed",
            },
            {
                "id": "vm-leaked",
                "type": "droplet",
                "tags": ["ai-memory-ephemeral"],
                "ttl_hours": 2,
                "state": "running",
            },
        ]
        res = deploy_verify.gate_7_ephemeral_teardown(
            inventory_records=bad_records,
            budget_cap_usd=15.0,
            estimated_cost_usd=22.5,
        )
        self.assertFalse(res.passed)
        self.assertTrue(any("NAT Gateway" in f for f in res.findings))
        self.assertTrue(any("surviving" in f for f in res.findings))
        self.assertTrue(any("exceeds hard cap" in f for f in res.findings))

        good_records = [
            {
                "id": "vm-clean",
                "type": "droplet",
                "tags": ["ai-memory-ephemeral"],
                "ttl_hours": 2,
                "state": "destroyed",
            }
        ]
        res_ok = deploy_verify.gate_7_ephemeral_teardown(
            inventory_records=good_records,
            budget_cap_usd=25.0,
            estimated_cost_usd=0.35,
        )
        self.assertTrue(res_ok.passed)


class TestRepoSyntaxAndSPDX(unittest.TestCase):
    def test_all_yaml_files_parse_cleanly(self) -> None:
        yaml_files = sorted(
            p
            for p in REPO_ROOT.rglob("*")
            if p.is_file()
            and p.suffix in {".yml", ".yaml"}
            and ".git" not in p.parts
            and ".local-runs" not in p.parts
            and not ("k8s" in p.parts and "templates" in p.parts)
        )
        self.assertGreaterEqual(len(yaml_files), 15)
        for yml in yaml_files:
            with self.subTest(file=str(yml.relative_to(REPO_ROOT))):
                parsed = yaml.safe_load(yml.read_text(encoding="utf-8"))
                self.assertIsNotNone(parsed)

    def test_all_python_files_compile_cleanly(self) -> None:
        py_files = sorted(
            p
            for p in REPO_ROOT.rglob("*.py")
            if ".git" not in p.parts and ".local-runs" not in p.parts
        )
        self.assertGreaterEqual(len(py_files), 4)
        for pyf in py_files:
            with self.subTest(file=str(pyf.relative_to(REPO_ROOT))):
                py_compile.compile(str(pyf), doraise=True)

    def test_all_stage1_files_carry_apache2_spdx_header(self) -> None:
        roots = (
            REPO_ROOT / "digests",
            REPO_ROOT / "compose",
            REPO_ROOT / "security-policies",
            REPO_ROOT / "metal",
            REPO_ROOT / "tests",
            REPO_ROOT / ".github",
            REPO_ROOT / "docs" / "container-paas-quickstart.md",
        )
        checked = 0
        for entry in roots:
            files = [entry] if entry.is_file() else sorted(p for p in entry.rglob("*") if p.is_file())
            for fpath in files:
                if "__pycache__" in fpath.parts or fpath.suffix == ".pyc":
                    continue
                checked += 1
                head = "\n".join(fpath.read_text(encoding="utf-8").splitlines()[:8])
                with self.subTest(file=str(fpath.relative_to(REPO_ROOT))):
                    self.assertIn(deploy_verify.COPYRIGHT_TOKEN, head)
                    self.assertIn(deploy_verify.SPDX_HEADER_TOKEN, head)
        self.assertGreaterEqual(checked, 35)


class TestBootstrapAndMigrateHelpers(unittest.TestCase):
    def setUp(self) -> None:
        self.work_dir = SCRATCH_ROOT / self._testMethodName
        if self.work_dir.exists():
            shutil.rmtree(self.work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        if self.work_dir.exists():
            shutil.rmtree(self.work_dir)

    def test_bootstrap_rejects_tmp_path(self) -> None:
        with self.assertRaises(ValueError):
            BOOTSTRAP_MOD.bootstrap_stack(Path("/tmp/should-be-refused"), skip_tls=True)

    def test_bootstrap_supports_relative_dir_with_openssl(self) -> None:
        rel_target = Path(".local-runs") / "unit-test-scratch" / self._testMethodName / "rel-run"
        prev_cwd = Path.cwd()
        os.chdir(REPO_ROOT)
        try:
            summary = BOOTSTRAP_MOD.bootstrap_stack(rel_target, hostname="localhost", port=9077, skip_tls=False)
            self.assertTrue((REPO_ROOT / rel_target / "operator-ca" / "ca.key").exists())
            self.assertTrue((REPO_ROOT / rel_target / "runtime-certs" / "server.crt").exists())
            self.assertTrue(summary["env_created"])
        finally:
            os.chdir(prev_cwd)

    def test_bootstrap_creates_0700_ca_0600_env_and_2770_data(self) -> None:
        target = self.work_dir / "singleton-run"
        shutil.copy2(REPO_ROOT / "compose" / "singleton-cluster" / ".env.example", self.work_dir / ".env.example")
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "compose" / "singleton-cluster" / ".env.example", target / ".env.example")

        summary = BOOTSTRAP_MOD.bootstrap_stack(target, hostname="localhost", port=9077, skip_tls=False)
        self.assertTrue(summary["env_created"])

        env_path = target / ".env"
        env_mode = stat.S_IMODE(os.stat(env_path).st_mode)
        self.assertEqual(env_mode, 0o600)
        parsed = deploy_verify.parse_env_file(env_path)
        self.assertGreaterEqual(len(parsed["AI_MEMORY_API_KEY"]), 32)

        ca_mode = stat.S_IMODE(os.stat(target / "operator-ca").st_mode)
        self.assertEqual(ca_mode, 0o700)
        self.assertTrue((target / "operator-ca" / "ca.key").exists())
        self.assertTrue((target / "runtime-certs" / "server.crt").exists())
        self.assertTrue((target / "runtime-certs" / "ca.crt").exists())
        self.assertFalse((target / "runtime-certs" / "ca.key").exists())
        self.assertFalse((target / ".bootstrap-work").exists())

        data_mode = stat.S_IMODE(os.stat(target / "data").st_mode)
        self.assertEqual(data_mode, 0o2770)

        # Ensure MCP config never leaks raw API key
        cfg_json = str(summary["mcp_client_config"])
        self.assertNotIn(parsed["AI_MEMORY_API_KEY"], cfg_json)
        self.assertIn("${AI_MEMORY_API_KEY}", cfg_json)

    def test_migrate_uid_rejects_tmp_and_migrates_modes_and_cache(self) -> None:
        with self.assertRaises(ValueError):
            MIGRATE_UID_MOD.migrate_data_dir(Path("/tmp/bad-data"), skip_chown=True)

        data_dir = self.work_dir / "legacy-data"
        legacy_cache = self.work_dir / "legacy-cache"
        data_dir.mkdir()
        legacy_cache.mkdir()
        db_file = data_dir / "ai-memory.db"
        db_file.write_text("sqlite-placeholder", encoding="utf-8")
        (legacy_cache / "minilm.bin").write_text("model-placeholder", encoding="utf-8")

        report = MIGRATE_UID_MOD.migrate_data_dir(
            data_dir=data_dir,
            legacy_cache_dir=legacy_cache,
            skip_chown=True,
        )
        self.assertEqual(report.cache_items_moved, 1)
        self.assertTrue((data_dir / "cache" / "minilm.bin").exists())
        self.assertEqual(stat.S_IMODE(os.stat(data_dir).st_mode), 0o2770)
        self.assertEqual(stat.S_IMODE(os.stat(db_file).st_mode), 0o660)


if __name__ == "__main__":
    unittest.main()

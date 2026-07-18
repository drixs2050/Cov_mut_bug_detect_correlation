import os
import re
import subprocess
from typing import Tuple

from data.configuration import (
    d4j_command,
    junit_run_cp as CONFIG_JUNIT_CP,
    pit_lib_dir,
    pit_version,
)

from utils.mcdc_utils import (
    _java_fqn_from_test_path,
    _which_or_raise,
)

class PITFailedException(Exception):
    pass


# Outer guard for all long-running subprocesses in this wrapper
TIMEOUT_SECS = int(os.environ.get("PIT_WRAPPER_TIMEOUT_SECS", "300"))


def check_pit_mutation(
    directory_path: str,
    bug_id: str,
    pit_report_dir: str,
    full_test_path: str,
    target_class_fqn: str,
) -> Tuple[int, int, int]:
    """
    Run PIT mutation for a **single LLM-generated test class** and a **single target class**
    in a Defects4J project, and return (killed, total, survivors).

    Args:
        directory_path: Defects4J project workdir, e.g.
            '/home/.../LLM4UT/d4j_proj_base/Chart_10/fixed'
        bug_id: string like 'Chart_10' (for logging only)
        pit_report_dir: directory where PIT reports and logs will be stored
        full_test_path: absolute path to the LLM-generated test .java file, e.g.
            '/home/.../d4j_proj_base/Chart_10/fixed/tests/...LLMGeneratedTests.java'
        target_class_fqn: fully-qualified class name to mutate, e.g.
            'org.jfree.chart.plot.CategoryPlot'

    Returns:
        (killed, total, survivors) as integers.

    Raises:
        PITFailedException on setup / PIT run failures or if we cannot parse a summary
        line from the PIT log, or if any guarded subprocess times out.
    """
    import time  # (still only used for logging if you want timestamps later)

    directory_path = os.path.abspath(directory_path)
    full_test_path = os.path.abspath(full_test_path)
    os.makedirs(pit_report_dir, exist_ok=True)

    debug_log_path = os.path.join(pit_report_dir, "pit_debug.log")
    logs_dir = os.path.join(pit_report_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    run_log_path = os.path.join(logs_dir, "pit_run.log")

    def dbg(msg: str) -> None:
        with open(debug_log_path, "a", encoding="utf-8") as f_dbg:
            f_dbg.write(msg.rstrip() + "\n")

    dbg("===== NEW check_pit_mutation call =====")
    dbg(f"bug_id={bug_id}")
    dbg(f"directory_path={directory_path}")
    dbg(f"full_test_path={full_test_path}")
    dbg(f"pit_report_dir={pit_report_dir}")
    dbg(f"target_class_fqn={target_class_fqn}")
    dbg(f"TIMEOUT_SECS={TIMEOUT_SECS}")

    if not os.path.isdir(directory_path):
        raise PITFailedException(f"Project directory missing: {directory_path}")
    if not os.path.isfile(full_test_path):
        raise PITFailedException(f"Test file not found: {full_test_path}")

    # --- PIT + JUnit configuration ---
    pit_lib = pit_lib_dir
    pit_version_cfg = pit_version

    dbg(f"pit_lib={pit_lib}")
    dbg(f"pit_version={pit_version_cfg}")

    if not os.path.isdir(pit_lib):
        raise PITFailedException(f"PIT lib dir does not exist: {pit_lib}")

    required_jars = [
        f"pitest-{pit_version_cfg}.jar",
        f"pitest-entry-{pit_version_cfg}.jar",
        f"pitest-command-line-{pit_version_cfg}.jar",
        "asm-9.6.jar",
        "asm-commons-9.6.jar",
        "asm-tree-9.6.jar",
        "asm-util-9.6.jar",
    ]
    for j in required_jars:
        jar_path = os.path.join(pit_lib, j)
        if not os.path.isfile(jar_path):
            raise PITFailedException(f"Missing required PIT/ASM jar: {jar_path}")
        dbg(f"found jar: {jar_path}")

    # Optional JUnit5 plugin
    junit5_plugin_jar = None
    for name in os.listdir(pit_lib):
        if name.startswith("pitest-junit5-plugin-") and name.endswith(".jar"):
            junit5_plugin_jar = os.path.join(pit_lib, name)
            dbg(f"found JUnit5 plugin jar: {junit5_plugin_jar}")
            break

    # JUnit runner CP: env override or configuration default
    junit_run_cp = os.environ.get("JUNIT_RUN_CP", CONFIG_JUNIT_CP)
    dbg(f"junit_run_cp={junit_run_cp}")

    # Thread/timeout/mutators (env-overridable; these are PIT-internal)
    pit_threads = int(os.environ.get("PIT_THREADS", "4"))
    pit_timeout_const = os.environ.get("PIT_TIMEOUT_CONST", "4000")
    pit_timeout_factor = os.environ.get("PIT_TIMEOUT_FACTOR", "1.50")
    pit_minion_xmx = os.environ.get("PIT_MINION_XMX", "2048m")
    pit_mutators = os.environ.get("PIT_MUTATORS", "ALL")

    dbg(f"pit_threads={pit_threads}")
    dbg(f"pit_timeout_const={pit_timeout_const}")
    dbg(f"pit_timeout_factor={pit_timeout_factor}")
    dbg(f"pit_minion_xmx={pit_minion_xmx}")
    dbg(f"pit_mutators={pit_mutators}")

    # --- required tools ---
    for cmd in ("defects4j", "java"):
        _which_or_raise(cmd)
        dbg(f"found tool: {cmd}")

    # --- Defects4J exports ---
    def _d4j_export(prop: str) -> str:
        cmd = [d4j_command, "export", "-p", prop, "-w", directory_path]
        dbg(f"Running defects4j export for {prop}: {' '.join(cmd)}")
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=TIMEOUT_SECS,
            )
        except subprocess.TimeoutExpired:
            dbg(f"defects4j export -p {prop} TIMED OUT after {TIMEOUT_SECS}s")
            raise PITFailedException(
                f"defects4j export -p {prop} timed out after {TIMEOUT_SECS}s"
            )
        if proc.returncode != 0:
            dbg(f"defects4j export -p {prop} FAILED with code {proc.returncode}")
            dbg(f"stderr:\n{proc.stderr}")
            raise PITFailedException(
                f"defects4j export -p {prop} failed: {proc.stderr.strip()}"
            )
        out = proc.stdout.strip()
        dbg(f"defects4j export -p {prop} -> {out}")
        return out

    cp_test_raw = _d4j_export("cp.test")
    bin_classes_rel = _d4j_export("dir.bin.classes")
    bin_tests_rel = _d4j_export("dir.bin.tests")
    src_dirs_rel = _d4j_export("dir.src.classes")  # may contain ':' for multiple roots

    bin_classes_abs = os.path.join(directory_path, bin_classes_rel)
    bin_tests_abs = os.path.join(directory_path, bin_tests_rel)
    src_dirs_arg = src_dirs_rel.replace(":", ",")

    dbg(f"bin_classes_rel={bin_classes_rel}")
    dbg(f"bin_classes_abs={bin_classes_abs}")
    dbg(f"bin_tests_rel={bin_tests_rel}")
    dbg(f"bin_tests_abs={bin_tests_abs}")
    dbg(f"src_dirs_rel={src_dirs_rel}")
    dbg(f"src_dirs_arg={src_dirs_arg}")
    dbg(f"cp_test_raw={cp_test_raw}")

    # Filter out old asm jars from cp.test
    cp_elems = [p for p in cp_test_raw.split(os.pathsep) if p]
    cp_test_no_old_asm = os.pathsep.join(
        [p for p in cp_elems if not re.search(r"/asm[^/]*\.jar$", p, re.IGNORECASE)]
    )
    dbg(f"cp_test_no_old_asm={cp_test_no_old_asm}")

    # --- derive test FQN from full_test_path ---
    test_class_fqn = _java_fqn_from_test_path(directory_path, full_test_path)
    dbg(f"test_class_fqn={test_class_fqn}")

    # --- defects4j compile & test sanity (strict) ---
    dbg("Running defects4j compile & test -r")
    try:
        proc_build = subprocess.run(
            ["defects4j", "compile"],
            cwd=directory_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=TIMEOUT_SECS,
        )
    except subprocess.TimeoutExpired:
        dbg(f"defects4j compile TIMED OUT after {TIMEOUT_SECS}s")
        raise PITFailedException(
            f"defects4j compile timed out after {TIMEOUT_SECS}s for {directory_path}"
        )
    if proc_build.returncode != 0:
        dbg("defects4j compile FAILED")
        dbg(f"stdout:\n{proc_build.stdout}")
        dbg(f"stderr:\n{proc_build.stderr}")
        raise PITFailedException(
            f"defects4j compile failed for {directory_path}:\n{proc_build.stderr}"
        )

    try:
        proc_test = subprocess.run(
            ["defects4j", "test", "-r"],
            cwd=directory_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=TIMEOUT_SECS,
        )
    except subprocess.TimeoutExpired:
        dbg(f"defects4j test -r TIMED OUT after {TIMEOUT_SECS}s")
        raise PITFailedException(
            f"defects4j test -r timed out after {TIMEOUT_SECS}s for {directory_path}"
        )
    if proc_test.returncode != 0:
        dbg("defects4j test -r FAILED")
        dbg(f"stdout:\n{proc_test.stdout}")
        dbg(f"stderr:\n{proc_test.stderr}")
        raise PITFailedException(
            f"defects4j test -r failed for {directory_path}:\n{proc_test.stderr}"
        )

    dbg("defects4j compile & test -r OK")

    # --- JUnit sanity for this specific test class (non-fatal on failure/timeout) ---
    junit_sanity_cp = os.pathsep.join(
        [
            bin_classes_abs,
            bin_tests_abs,
            cp_test_no_old_asm,
            junit_run_cp,
        ]
    )
    dbg(f"junit_sanity_cp={junit_sanity_cp}")

    try:
        proc_junit = subprocess.run(
            [
                "java",
                f"-Duser.dir={directory_path}",
                "-cp",
                junit_sanity_cp,
                "org.junit.runner.JUnitCore",
                test_class_fqn,
            ],
            cwd=directory_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=TIMEOUT_SECS,
        )
        dbg(f"JUnit sanity exit code={proc_junit.returncode}")
        if proc_junit.returncode != 0:
            dbg("JUnit sanity FAILED (continuing; PIT may still run)")
            dbg(f"stdout:\n{proc_junit.stdout}")
            dbg(f"stderr:\n{proc_junit.stderr}")
    except subprocess.TimeoutExpired:
        dbg(f"JUnit sanity TIMED OUT after {TIMEOUT_SECS}s (continuing; PIT may still run)")

    # --- assemble PIT launch classpath (ASM first; CLASSES before TESTS) ---
    pit_cp_parts = [
        junit_run_cp,
        os.path.join(pit_lib, "asm-9.6.jar"),
        os.path.join(pit_lib, "asm-commons-9.6.jar"),
        os.path.join(pit_lib, "asm-tree-9.6.jar"),
        os.path.join(pit_lib, "asm-util-9.6.jar"),
        bin_classes_abs,
        bin_tests_abs,
        cp_test_no_old_asm,
        os.path.join(pit_lib, f"pitest-{pit_version_cfg}.jar"),
        os.path.join(pit_lib, f"pitest-entry-{pit_version_cfg}.jar"),
        os.path.join(pit_lib, f"pitest-command-line-{pit_version_cfg}.jar"),
    ]
    if junit5_plugin_jar:
        pit_cp_parts.append(junit5_plugin_jar)

    pit_cp = os.pathsep.join(pit_cp_parts)
    dbg(f"pit_cp={pit_cp}")

    # --- run PIT once: specific target class + specific test class ---
    with open(run_log_path, "w", encoding="utf-8") as run_log:
        run_log.write(f"[PIT] bug_id={bug_id}\n")
        run_log.write(f"[PIT] class={target_class_fqn}\n")
        run_log.write(f"[PIT] test ={test_class_fqn}\n")
        run_log.write(f"[PIT] srcDirs={src_dirs_arg}\n")
        run_log.write(
            "[PIT] timeoutConst={}  timeoutFactor={}  minionXmx={}  threads={}\n".format(
                pit_timeout_const, pit_timeout_factor, pit_minion_xmx, pit_threads
            )
        )
        run_log.flush()

        base_flags = [
            "--reportDir",
            pit_report_dir,
            "--sourceDirs",
            src_dirs_arg,
            "--threads",
            str(pit_threads),
            "--outputFormats",
            "HTML",
            "--testPlugin",
            "junit",
            "--timeoutConst",
            str(pit_timeout_const),
            "--timeoutFactor",
            str(pit_timeout_factor),
            "--jvmArgs",
            f"-Xmx{pit_minion_xmx}",
            "--mutators",
            pit_mutators,
            "--verbose",
        ]

        cmd = [
            "java",
            f"-Duser.dir={directory_path}",
            "-Xmx4g",
            "-cp",
            pit_cp,
            "org.pitest.mutationtest.commandline.MutationCoverageReport",
            *base_flags,
            "--targetClasses",
            target_class_fqn,
            "--targetTests",
            test_class_fqn,
        ]
        dbg("CMD_PIT=" + " ".join(cmd))
        run_log.write("\n[RUN] " + " ".join(cmd) + "\n")
        run_log.flush()

        try:
            proc_pit = subprocess.run(
                cmd,
                cwd=directory_path,
                stdout=run_log,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=TIMEOUT_SECS,
            )
            dbg(f"PIT exit code={proc_pit.returncode}")
            run_log.write(f"\n[EXIT_CODE] {proc_pit.returncode}\n")
            run_log.flush()
        except subprocess.TimeoutExpired:
            dbg(f"PIT run TIMED OUT after {TIMEOUT_SECS}s")
            run_log.write(f"\n[TIMEOUT] PIT run exceeded {TIMEOUT_SECS}s\n")
            run_log.flush()
            raise PITFailedException(
                f"PIT run timed out after {TIMEOUT_SECS}s. See run log:\n  {run_log_path}"
            )

    if proc_pit.returncode != 0:
        raise PITFailedException(
            "PIT run failed. See run log:\n  {}".format(run_log_path)
        )

    # --- parse killed/total/survivors from PIT log ---
    killed, total, survivors = _parse_pit_summary_from_log(run_log_path, dbg)
    dbg(f"FINAL killed={killed}, total={total}, survivors={survivors}")
    return killed, total, survivors


def _parse_pit_summary_from_log(
    run_log_path: str,
    dbg,
) -> Tuple[int, int, int]:
    """
    Parse the PIT console log and return (killed, total, survivors).

    We look for the last line of the form:
        'Generated N mutations Killed K (P%)'

    and optionally:
        'Mutations with no coverage   X'

    survivors = max(total - killed - no_cov, 0) if we find no_cov,
    otherwise survivors = max(total - killed, 0).
    """
    if not os.path.isfile(run_log_path):
        raise PITFailedException(f"RUN log not found: {run_log_path}")

    with open(run_log_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()

    # summary line with Generated/Killed/Pct
    summary_matches = re.findall(
        r"Generated\s+(\d+)\s+mutations\s+Killed\s+(\d+)\s+\(([0-9.]+)%",
        text,
    )
    if not summary_matches:
        dbg("[DEBUG] No PIT summary line found in log.")
        raise PITFailedException(
            "Could not find PIT summary line in log. See:\n  {}".format(run_log_path)
        )

    total_str, killed_str, pct_str = summary_matches[-1]
    total = int(total_str)
    killed = int(killed_str)
    dbg(f"[DEBUG] PIT summary from log: total={total}, killed={killed}, pct={pct_str}")

    # optional: "Mutations with no coverage"
    no_cov_matches = re.findall(
        r"Mutations with no coverage\s+(\d+)", text, flags=re.IGNORECASE
    )
    if no_cov_matches:
        no_cov = int(no_cov_matches[-1])
        dbg(f"[DEBUG] PIT 'no coverage' from log: {no_cov}")
        survivors = total - killed - no_cov
    else:
        no_cov = None
        dbg("[DEBUG] No 'Mutations with no coverage' line found; using total-killed.")
        survivors = total - killed

    if survivors < 0:
        survivors = 0

    return killed, total, survivors

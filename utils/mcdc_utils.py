import os
import re
import csv
import shutil
import subprocess
import time
from typing import Optional, Dict, List, Tuple
import pandas as pd
import zipfile
from subprocess import TimeoutExpired



from data.configuration import (
    code_base,
    d4j_command,
    codecover_lib_dir,
    codecover_plugins_dir,
    junit_run_cp as CONFIG_JUNIT_CP,
)



class MCDCFailedException(RuntimeError):
    """Raised when MC/DC coverage computation fails for a project."""


def _which_or_raise(cmd: str) -> str:
    path = shutil.which(cmd)
    if path is None:
        raise MCDCFailedException(f"Required command '{cmd}' not found in PATH.")
    return path


def _write_ant_file(out_dir: str, exclude_list_file: str) -> str:
    """
    Render build-codecover.xml into `out_dir`, mirroring write_ant_file in
    mcdc_batch_random.sh (static excludes + dynamic excludes from exclude.list).
    """
    if os.path.exists(exclude_list_file) and os.path.getsize(exclude_list_file) > 0:
        with open(exclude_list_file, "r", encoding="utf-8") as f:
            excludes_xml = "".join(
                f'          <exclude name="{line.strip()}"/>\n'
                for line in f
                if line.strip()
            )
    else:
        excludes_xml = ""

    ant_path = os.path.join(out_dir, "build-codecover.xml")
    ant_content = f"""<project name="cc" default="instrument-sources">
  <taskdef name="codecover" classname="org.codecover.ant.CodecoverTask" classpath="${{codecover.lib}}/codecover-ant.jar"/>
  <target name="instrument-sources">
    <mkdir dir="${{instr.src}}"/>
    <codecover>
      <instrument containerId="c" language="java" destination="${{instr.src}}" charset="UTF-8" copyUninstrumented="yes">
        <source dir="${{source.dir}}">
          <include name="**/*.java"/>
          <!-- never instrument metadata-only sources -->
          <exclude name="**/package-info.java"/>
          <exclude name="**/module-info.java"/>
{excludes_xml.rstrip()}
        </source>
      </instrument>
      <save containerId="c" filename="${{container}}"/>
    </codecover>
  </target>
</project>
"""
    with open(ant_path, "w", encoding="utf-8") as f:
        f.write(ant_content)
    return ant_path


def _extract_offending_sources_from_instrument_log(log_text: str, src_dir_abs: str):
    """
    Reimplementation of the bash grep/AWK logic for instrumentation failures.
    Returns a set of offending absolute paths.
    """
    offending = set()
    # any "<src_dir_abs>/...something.java"
    pattern = re.compile(re.escape(src_dir_abs.rstrip("/")) + r"/\S+?\.java")
    for m in pattern.finditer(log_text):
        offending.add(m.group(0))

    # extra: "A file could not be parsed:" next line is absolute path
    lines = log_text.splitlines()
    for i, line in enumerate(lines):
        if "A file could not be parsed" in line:
            if i + 1 < len(lines):
                cand = lines[i + 1].strip()
                if cand.startswith(src_dir_abs) and cand.endswith(".java"):
                    offending.add(cand)

    return offending


def _extract_offending_sources_from_compile_err(err_text: str, instr_src_dir: str):
    """
    Extract failing instrumented sources from javac stderr log.
    Matches "<instr_src_dir>/...Foo.java:".
    """
    offending = set()
    pattern = re.compile(re.escape(instr_src_dir.rstrip("/")) + r"/[^:]+?\.java")
    for m in pattern.finditer(err_text):
        offending.add(m.group(0))
    return offending


def _java_fqn_from_test_path(project_root: str, full_test_path: str) -> str:
    """
    Convert a Java test source path into its FQN.

    Primary assumption (matches your example):
        <project_root>/tests/org/jfree/.../FooLLMGeneratedTests.java

    If no "/tests/" segment is found, tries:
        - /src/test/java/
        - /src/test/

    as roots; otherwise falls back to relpath from project_root and strips a
    leading 'src'/'test'/'tests' segment if present.
    """
    project_root = os.path.abspath(project_root)
    full_test_path = os.path.abspath(full_test_path)

    if not full_test_path.endswith(".java"):
        raise ValueError(f"Test path does not look like a .java file: {full_test_path}")

    rel: Optional[str] = None

    # Preferred: .../tests/...
    marker = os.sep + "tests" + os.sep
    idx = full_test_path.find(marker)
    if idx != -1:
        rel = full_test_path[idx + len(marker):]
    else:
        # Typical Maven-style roots
        for m in (os.sep + "src" + os.sep + "test" + os.sep + "java" + os.sep,
                  os.sep + "src" + os.sep + "test" + os.sep):
            idx2 = full_test_path.find(m)
            if idx2 != -1:
                rel = full_test_path[idx2 + len(m):]
                break

    if rel is None:
        # Fallback: relpath from project_root; drop leading src/test/tests if obvious
        rel = os.path.relpath(full_test_path, project_root)
        parts = rel.split(os.sep)
        if parts and parts[0] in {"src", "test", "tests"} and len(parts) > 1:
            rel = os.path.join(*parts[1:])

    if rel.endswith(".java"):
        rel = rel[:-5]
    return rel.replace(os.sep, ".")


def _aggregate_strict_condition(summary_csv_path: str) -> Dict[str, float]:
    """
    AWK-equivalent aggregation from summary.csv:

    - Prefer 'class' rows; fallback to 'source file'/'file'
    - Only count rows with (covered > 0 && total > 0)
    """
    if not os.path.exists(summary_csv_path):
        raise MCDCFailedException(f"summary.csv not found at {summary_csv_path}")

    with open(summary_csv_path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            raise MCDCFailedException("summary.csv is empty")

        idx_map = {h.strip(): i for i, h in enumerate(header)}

        def _idx(name: str, default: Optional[int] = None) -> Optional[int]:
            return idx_map.get(name, default)

        i_type = _idx("type", 2)
        i_cov = _idx("Strict Condition Coverage covered")
        i_tot = _idx("Strict Condition Coverage total")

        if i_cov is None or i_tot is None:
            # Fallback: last 5 fields = covered, uncovered, total, coverage, coverage
            n = len(header)
            i_cov = n - 5
            i_tot = n - 3

        totalC_class = totalT_class = 0
        totalC_file = totalT_file = 0
        any_class = any_file = False

        for row in reader:
            if not row:
                continue
            if i_type is None or i_cov is None or i_tot is None:
                continue
            if i_type >= len(row) or i_cov >= len(row) or i_tot >= len(row):
                continue

            typ = row[i_type].strip().lower()
            try:
                sc_cov = int(float(row[i_cov]))
                sc_tot = int(float(row[i_tot]))
            except ValueError:
                continue

            if sc_cov > 0 and sc_tot > 0:
                if typ == "class":
                    any_class = True
                    totalC_class += sc_cov
                    totalT_class += sc_tot
                elif typ in {"source file", "file"}:
                    any_file = True
                    totalC_file += sc_cov
                    totalT_file += sc_tot

    if any_class and totalT_class > 0:
        totalC, totalT = totalC_class, totalT_class
    elif any_file and totalT_file > 0:
        totalC, totalT = totalC_file, totalT_file
    else:
        raise MCDCFailedException("No Strict Condition data found in summary.csv")

    if totalC > totalT:
        totalC = totalT  # Safety guard

    pct = 100.0 * totalC / totalT if totalT > 0 else 0.0
    return {
        "strict_condition_percentage": pct,
        "strict_condition_covered": float(totalC),
        "strict_condition_total": float(totalT),
    }


def check_mcdc_coverage(
    directory_path: str,
    bug_id: str,
    mcdc_report_dir: str,
    full_test_path: str,
    timeout_secs: int = 100,
) -> Dict[str, object]:
    """
    Compute MC/DC (Strict Condition) coverage for a *single* LLM-generated test file
    using CodeCover, but DO NOT aggregate coverage numbers.

    On success, returns:
        {
            "bug_id": bug_id,
            "test_class": <FQN of test>,
            "summary_csv_path": <path to summary.csv>,
            "summary_csv": <pandas.DataFrame of the CSV>,
        }

    All external tool invocations (defects4j, ant, javac, java/JUnit, codecover-batch)
    are bounded by `timeout_secs` seconds and will raise MCDCFailedException on timeout.
    """
    import zipfile  # local import so this function is self-contained

    directory_path = os.path.abspath(directory_path)
    full_test_path = os.path.abspath(full_test_path)
    os.makedirs(mcdc_report_dir, exist_ok=True)

    # Simple debug log in report base
    debug_log_path = os.path.join(mcdc_report_dir, "mcdc_debug.log")

    def dbg(msg: str) -> None:
        with open(debug_log_path, "a", encoding="utf-8") as f_dbg:
            f_dbg.write(msg.rstrip() + "\n")

    dbg("===== NEW check_mcdc_coverage call =====")
    dbg(f"bug_id={bug_id}")
    dbg(f"directory_path={directory_path}")
    dbg(f"full_test_path={full_test_path}")
    dbg(f"mcdc_report_dir={mcdc_report_dir}")

    # --- Pre-run cleanup: remove any stale CodeCover containers (.tsc) ---
    try:
        for name in os.listdir(mcdc_report_dir):
            if name.endswith(".tsc"):
                tsc_path = os.path.join(mcdc_report_dir, name)
                try:
                    os.remove(tsc_path)
                    dbg(f"Removed stale TSC before run: {tsc_path}")
                except OSError as exc:
                    dbg(f"WARNING: failed to remove stale TSC {tsc_path}: {exc}")
    except Exception as exc:
        dbg(f"WARNING: exception while scanning for stale TSC files: {exc}")

    # --- CodeCover + JUnit from configuration, not env ---
    codecover_lib = codecover_lib_dir
    codecover_plugins = codecover_plugins_dir

    dbg(f"codecover_lib={codecover_lib}")
    dbg(f"codecover_plugins={codecover_plugins}")

    if not os.path.isdir(codecover_lib):
        raise MCDCFailedException(
            f"Configured codecover_lib_dir does not exist:\n  {codecover_lib}"
        )

    batch_jar = os.path.join(codecover_lib, "codecover-batch.jar")
    if not os.path.isfile(batch_jar):
        raise MCDCFailedException(
            "codecover-batch.jar not found in configured codecover_lib_dir.\n"
            f"  Expected at: {batch_jar}"
        )

    if not os.path.isdir(codecover_plugins):
        raise MCDCFailedException(
            f"Configured codecover_plugins_dir does not exist:\n  {codecover_plugins}"
        )

    # JUnit runner CP: env may override, otherwise use config default
    junit_run_cp = os.environ.get("JUNIT_RUN_CP", CONFIG_JUNIT_CP)
    dbg(f"junit_run_cp={junit_run_cp}")

    # --- required tools present? ---
    for cmd in ("java", "javac", "javap", "ant"):
        _which_or_raise(cmd)
        dbg(f"found tool: {cmd}")

    # --- Defects4J exports (dir.src.classes, cp.compile, cp.test) ---
    def _d4j_export(prop: str) -> str:
        cmd = [d4j_command, "export", "-p", prop, "-w", directory_path]
        dbg(f"Running defects4j export for {prop}: {' '.join(cmd)}")
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout_secs,
            )
        except subprocess.TimeoutExpired as exc:
            dbg(f"defects4j export -p {prop} TIMED OUT after {timeout_secs}s")
            raise MCDCFailedException(
                f"Timeout ({timeout_secs}s) while running defects4j export -p {prop}"
            ) from exc

        if proc.returncode != 0:
            dbg(f"defects4j export -p {prop} FAILED with code {proc.returncode}")
            dbg(f"stderr:\n{proc.stderr}")
            raise MCDCFailedException(
                f"defects4j export -p {prop} failed: {proc.stderr.strip()}"
            )
        out = proc.stdout.strip()
        dbg(f"defects4j export -p {prop} -> {out}")
        return out

    src_dir_rel = _d4j_export("dir.src.classes")
    src_dir_abs = os.path.join(directory_path, src_dir_rel)
    if not os.path.isdir(src_dir_abs):
        raise MCDCFailedException(f"Source dir missing: {src_dir_abs}")
    dbg(f"src_dir_rel={src_dir_rel}")
    dbg(f"src_dir_abs={src_dir_abs}")

    cp_compile = _d4j_export("cp.compile")
    cp_test = _d4j_export("cp.test")
    dbg(f"cp_compile={cp_compile}")
    dbg(f"cp_test={cp_test}")

    cp_all_compile = f"{cp_compile}:{cp_test}:{junit_run_cp}:{codecover_plugins}/*"
    dbg(f"cp_all_compile={cp_all_compile}")

    # --- auto-exclude loop: instrument + compile instrumented sources ---
    exclude_list = os.path.join(mcdc_report_dir, "exclude.list")
    if not os.path.exists(exclude_list):
        open(exclude_list, "w", encoding="utf-8").close()

    excl_summary_instr = os.path.join(mcdc_report_dir, "excluded_by_instrument.txt")
    excl_summary_compile = os.path.join(mcdc_report_dir, "excluded_by_compile.txt")
    open(excl_summary_instr, "w", encoding="utf-8").close()
    open(excl_summary_compile, "w", encoding="utf-8").close()

    max_tries = 12
    tsc_symlink = os.path.join(mcdc_report_dir, "test-session-container.tsc")
    instr_log_path = os.path.join(mcdc_report_dir, "instrument.log")
    compile_err_path = os.path.join(mcdc_report_dir, "compile.err")

    for attempt in range(1, max_tries + 1):
        dbg(f"--- instrument/compile attempt {attempt}/{max_tries} ---")
        ant_file = _write_ant_file(mcdc_report_dir, exclude_list)
        dbg(f"ant build file written: {ant_file}")

        instr_src_dir = os.path.join(mcdc_report_dir, "instrumented-src")
        if os.path.isdir(instr_src_dir):
            shutil.rmtree(instr_src_dir)

        new_tsc = os.path.join(
            mcdc_report_dir, f"test-session-container-{int(time.time() * 1e9)}.tsc"
        )

        # ---- Instrumentation ----
        cmd_instr = [
            "ant",
            "-f",
            ant_file,
            "instrument-sources",
            f"-Dcodecover.lib={codecover_lib}",
            f"-Dsource.dir={src_dir_abs}",
            f"-Dinstr.src={instr_src_dir}",
            f"-Dcontainer={new_tsc}",
        ]
        dbg(f"CMD_INSTR: {' '.join(cmd_instr)}")
        try:
            proc = subprocess.run(
                cmd_instr,
                cwd=mcdc_report_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=timeout_secs,
            )
        except subprocess.TimeoutExpired as exc:
            dbg(f"Instrumentation (ant) TIMED OUT after {timeout_secs}s")
            raise MCDCFailedException(
                f"Timeout ({timeout_secs}s) during CodeCover instrumentation step "
                f"(see {instr_log_path})"
            ) from exc

        log_text = proc.stdout or ""
        with open(instr_log_path, "w", encoding="utf-8") as f_log:
            f_log.write(log_text)

        success = proc.returncode == 0 and "BUILD SUCCESSFUL" in log_text
        dbg(f"instrumentation returncode={proc.returncode}, success={success}")
        dbg(f"instrument.log at: {instr_log_path}")

        if not success:
            offending_abs = _extract_offending_sources_from_instrument_log(
                log_text, src_dir_abs
            )
            dbg(f"instrument offending_abs={list(offending_abs)}")
            if not offending_abs:
                raise MCDCFailedException(
                    f"[instrument] failed but could not detect offending files. "
                    f"See {instr_log_path}"
                )

            current_excl = set()
            if os.path.exists(exclude_list):
                with open(exclude_list, "r", encoding="utf-8") as f:
                    current_excl = {line.strip() for line in f if line.strip()}

            new_rel = sorted(
                {
                    os.path.relpath(p, src_dir_abs)
                    for p in offending_abs
                    if os.path.commonpath([src_dir_abs, p]) == src_dir_abs
                }
            )
            new_rel = [p for p in new_rel if p not in current_excl]

            dbg(f"instrument new_rel (to exclude)={new_rel}")

            if not new_rel:
                raise MCDCFailedException(
                    f"[instrument] no new files to exclude; stopping to avoid loop. "
                    f"See {instr_log_path}"
                )

            with open(excl_summary_instr, "a", encoding="utf-8") as f:
                for p in new_rel:
                    f.write(p + "\n")

            with open(exclude_list, "a", encoding="utf-8") as f:
                for p in new_rel:
                    f.write(p + "\n")

            with open(exclude_list, "r", encoding="utf-8") as f:
                uniq = sorted({line.strip() for line in f if line.strip()})
            with open(exclude_list, "w", encoding="utf-8") as f:
                for p in uniq:
                    f.write(p + "\n")

            if attempt >= max_tries:
                raise MCDCFailedException(
                    f"[instrument] reached {max_tries} attempts. "
                    f"See {instr_log_path}"
                )
            continue  # retry instrumentation

        # ---- Instrumentation OK: manage container symlink/copy ----
        if os.path.exists(tsc_symlink):
            os.remove(tsc_symlink)
        try:
            os.symlink(os.path.basename(new_tsc), tsc_symlink)
            dbg(f"tsc_symlink created pointing to {new_tsc}")
        except OSError:
            shutil.copyfile(new_tsc, tsc_symlink)
            dbg(f"tsc_symlink copy created at {tsc_symlink} (no symlink support)")

        # ---- Compile instrumented sources ----
        classes_instr_dir = os.path.join(mcdc_report_dir, "classes-instr")
        if os.path.isdir(classes_instr_dir):
            shutil.rmtree(classes_instr_dir)
        os.makedirs(classes_instr_dir, exist_ok=True)

        sources_list = os.path.join(mcdc_report_dir, "sources.list")
        with open(sources_list, "w", encoding="utf-8") as f:
            for root, _dirs, files in os.walk(instr_src_dir):
                for name in files:
                    if name.endswith(".java"):
                        f.write(os.path.join(root, name) + "\n")
        dbg(f"sources_list written at: {sources_list}")

        cmd_javac = [
            "javac",
            "-g",
            "-cp",
            cp_all_compile,
            "-d",
            classes_instr_dir,
            f"@{sources_list}",
        ]
        dbg(f"CMD_JAVAC: {' '.join(cmd_javac)}")
        try:
            proc_compile = subprocess.run(
                cmd_javac,
                cwd=mcdc_report_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout_secs,
            )
        except subprocess.TimeoutExpired as exc:
            dbg(f"javac TIMED OUT after {timeout_secs}s")
            raise MCDCFailedException(
                f"Timeout ({timeout_secs}s) during javac compilation of "
                f"instrumented sources (see {compile_err_path})"
            ) from exc

        with open(compile_err_path, "w", encoding="utf-8") as f_err:
            f_err.write(proc_compile.stderr or "")
        dbg(f"javac returncode={proc_compile.returncode}")
        dbg(f"compile.err at: {compile_err_path}")

        if proc_compile.returncode == 0:
            dbg("compile OK, leaving auto-exclude loop")
            break  # compile OK

        # ---- Compile failed: auto-exclude offending instrumented files ----
        err_text = proc_compile.stderr or ""
        offending_abs = _extract_offending_sources_from_compile_err(
            err_text, instr_src_dir
        )
        dbg(f"compile offending_abs={list(offending_abs)}")
        if not offending_abs:
            raise MCDCFailedException(
                f"[compile] failed but could not detect offending files. "
                f"See {compile_err_path}"
            )

        current_excl = set()
        if os.path.exists(exclude_list):
            with open(exclude_list, "r", encoding="utf-8") as f:
                current_excl = {line.strip() for line in f if line.strip()}

        new_rel = sorted(
            {
                os.path.relpath(p, instr_src_dir)
                for p in offending_abs
                if os.path.commonpath([instr_src_dir, p]) == instr_src_dir
            }
        )
        new_rel = [p for p in new_rel if p not in current_excl]
        dbg(f"compile new_rel (to exclude)={new_rel}")

        if not new_rel:
            raise MCDCFailedException(
                f"[compile] no new files to exclude; stopping to avoid loop. "
                f"See {compile_err_path}"
            )

        with open(excl_summary_compile, "a", encoding="utf-8") as f:
            for p in new_rel:
                f.write(p + "\n")

        with open(exclude_list, "a", encoding="utf-8") as f:
            for p in new_rel:
                f.write(p + "\n")

        with open(exclude_list, "r", encoding="utf-8") as f:
            uniq = sorted({line.strip() for line in f if line.strip()})
        with open(exclude_list, "w", encoding="utf-8") as f:
            for p in uniq:
                f.write(p + "\n")

        if attempt >= max_tries:
            raise MCDCFailedException(
                f"[compile] reached {max_tries} attempts. "
                f"See {compile_err_path}"
            )
        # else retry loop
    # --- end auto-exclude loop ---

    # --- derive the single test FQN from the .java file path ---
    test_class_fqn = _java_fqn_from_test_path(directory_path, full_test_path)
    dbg(f"test_class_fqn={test_class_fqn}")

    # --- run *only* this test class with JUnit + CodeCover ---
    logs_all_dir = os.path.join(mcdc_report_dir, "logs_all")
    os.makedirs(logs_all_dir, exist_ok=True)
    run_all_log = os.path.join(mcdc_report_dir, "run_all.log")
    dbg(f"logs_all_dir={logs_all_dir}")
    dbg(f"run_all_log={run_all_log}")

    # Clean up any old CLF files so this run only considers the current test's CLF.
    for name in os.listdir(logs_all_dir):
        if name.endswith(".clf"):
            try:
                os.remove(os.path.join(logs_all_dir, name))
                dbg(f"Removed stale CLF: {name}")
            except OSError as exc:
                dbg(f"WARNING: failed to remove stale CLF {name}: {exc}")

    clf_path = os.path.join(
        logs_all_dir, test_class_fqn.replace(".", "_") + ".clf"
    )
    dbg(f"clf_path={clf_path}")

    # Pre-create the CLF file so CodeCover always writes to this exact path.
    open(clf_path, "w", encoding="utf-8").close()

    cp_run = (
        f"{classes_instr_dir}:{cp_test}:{junit_run_cp}:"
        f"{codecover_lib}/*:{codecover_plugins}/*"
    )
    dbg(f"cp_run={cp_run}")

    with open(run_all_log, "a", encoding="utf-8") as run_log:
        run_log.write(
            f"[run 1/1] {test_class_fqn} -> {os.path.basename(clf_path)}\n"
        )
        cmd_junit = [
            "java",
            "-cp",
            cp_run,
            f"-Dorg.codecover.coverage-log-file={clf_path}",
            "org.junit.runner.JUnitCore",
            test_class_fqn,
        ]
        run_log.write("CMD_JUNIT=" + " ".join(cmd_junit) + "\n")
        run_log.flush()
        dbg("Running JUnitCore for MC/DC")
        dbg("CMD_JUNIT=" + " ".join(cmd_junit))

        try:
            proc_run = subprocess.run(
                cmd_junit,
                cwd=directory_path,
                stdout=run_log,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=timeout_secs,
            )
            run_log.write(f"EXIT_CODE={proc_run.returncode}\n")
            run_log.flush()
            dbg(f"JUnitCore returncode={proc_run.returncode}")
        except subprocess.TimeoutExpired as exc:
            run_log.write(f"TIMEOUT after {timeout_secs}s\n")
            run_log.flush()
            dbg(f"JUnitCore TIMED OUT after {timeout_secs}s")
            # Ensure CLF exists but is empty (mirror bash behavior)
            open(clf_path, "w", encoding="utf-8").close()
            raise MCDCFailedException(
                f"Timeout ({timeout_secs}s) while running JUnitCore for "
                f"{test_class_fqn} (see {run_all_log})"
            ) from exc

    if proc_run.returncode != 0:
        # Mirror bash: ensure the CLF exists but is empty if JUnit fails
        dbg("JUnitCore failed; creating empty CLF")
        open(clf_path, "w", encoding="utf-8").close()

    # --- analyze CLFs into sessions, merge, and report ---
    clf_files_all = [
        os.path.join(logs_all_dir, name)
        for name in os.listdir(logs_all_dir)
        if name.endswith(".clf")
    ]
    clf_sizes = [(os.path.basename(p), os.path.getsize(p)) for p in clf_files_all]
    dbg(f"All CLF files (name, size)={clf_sizes}")

    clfs = [p for p in clf_files_all if os.path.getsize(p) > 0]
    if not clfs:
        raise MCDCFailedException(
            "No non-empty CLF files produced.\n"
            f"  Inspect run log: {run_all_log}\n"
            f"  Instrumentation log: {instr_log_path}\n"
            f"  Compile log: {compile_err_path}\n"
            f"  Debug log: {debug_log_path}\n"
            f"  CLF files & sizes: {clf_sizes}"
        )

    run_tag = str(int(time.time() * 1e9))
    session_names_file = os.path.join(mcdc_report_dir, "session_names_all.txt")
    with open(session_names_file, "w", encoding="utf-8") as f_sess:
        for clf in clfs:
            sess_name = f"{run_tag}_{os.path.splitext(os.path.basename(clf))[0]}"
            f_sess.write(sess_name + "\n")
            cmd_analyze = [
                "java",
                "-jar",
                batch_jar,
                "analyze",
                "-c",
                tsc_symlink,
                "-g",
                clf,
                "-n",
                sess_name,
                "--add-plugin-dir",
                os.path.join(codecover_lib, "plugins"),
                "--add-plugin-dir",
                codecover_plugins,
            ]
            dbg("CMD_ANALYZE=" + " ".join(cmd_analyze))
            try:
                subprocess.run(
                    cmd_analyze,
                    cwd=mcdc_report_dir,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    timeout=timeout_secs,
                )
            except subprocess.TimeoutExpired as exc:
                dbg(
                    f"codecover-batch analyze TIMED OUT after {timeout_secs}s "
                    f"for CLF {os.path.basename(clf)}"
                )
                raise MCDCFailedException(
                    f"Timeout ({timeout_secs}s) during CodeCover analyze step "
                    f"for {os.path.basename(clf)} (see {debug_log_path})"
                ) from exc

    with open(session_names_file, "r", encoding="utf-8") as f:
        sess_names = [line.strip() for line in f if line.strip()]
    dbg(f"sess_names={sess_names}")
    if not sess_names:
        raise MCDCFailedException("No valid sessions to merge.")

    merged_name = f"ALL_{int(time.time())}"
    session_args = []
    for s in sess_names:
        session_args.extend(["-s", s])

    cmd_merge = [
        "java",
        "-jar",
        batch_jar,
        "merge-sessions",
        "-c",
        tsc_symlink,
        "-n",
        merged_name,
        *session_args,
        "--add-plugin-dir",
        os.path.join(codecover_lib, "plugins"),
    ]
    dbg("CMD_MERGE=" + " ".join(cmd_merge))
    try:
        proc_merge = subprocess.run(
            cmd_merge,
            cwd=mcdc_report_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout_secs,
        )
    except subprocess.TimeoutExpired as exc:
        dbg(f"merge-sessions TIMED OUT after {timeout_secs}s")
        raise MCDCFailedException(
            f"Timeout ({timeout_secs}s) during CodeCover merge-sessions step "
            f"(see {debug_log_path})"
        ) from exc

    dbg(f"merge-sessions returncode={proc_merge.returncode}")
    if proc_merge.returncode != 0:
        raise MCDCFailedException("merge-sessions failed")

    # --- CSV report generation ---
    csv_jar = os.path.join(
        codecover_plugins, "org.codecover.report.csv_1.0.1.2.jar"
    )
    dbg(f"csv_jar={csv_jar}")
    if not os.path.exists(csv_jar):
        raise MCDCFailedException(f"CSV report plugin jar not found at {csv_jar}")

    template_rel = "report-templates/CSV_Report.xml"
    template_out_path = os.path.join(mcdc_report_dir, template_rel)
    if not os.path.exists(template_out_path):
        os.makedirs(os.path.dirname(template_out_path), exist_ok=True)
        with zipfile.ZipFile(csv_jar, "r") as zf:
            zf.extract(template_rel, mcdc_report_dir)
        dbg(f"CSV_Report.xml extracted to {template_out_path}")
    else:
        dbg(f"CSV_Report.xml already present at {template_out_path}")

    summary_csv_path = os.path.join(mcdc_report_dir, "summary.csv")
    cmd_report = [
        "java",
        "-jar",
        batch_jar,
        "report",
        "-c",
        tsc_symlink,
        "-s",
        merged_name,
        "-t",
        template_out_path,
        "-d",
        summary_csv_path,
        "--add-plugin-dir",
        os.path.join(codecover_lib, "plugins"),
        "--add-plugin-dir",
        codecover_plugins,
    ]
    dbg("CMD_REPORT=" + " ".join(cmd_report))
    try:
        proc_report = subprocess.run(
            cmd_report,
            cwd=mcdc_report_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout_secs,
        )
    except subprocess.TimeoutExpired as exc:
        dbg(f"report TIMED OUT after {timeout_secs}s")
        raise MCDCFailedException(
            f"Timeout ({timeout_secs}s) during CodeCover report step "
            f"(see {debug_log_path})"
        ) from exc

    dbg(f"report returncode={proc_report.returncode}")
    dbg(f"summary_csv_path={summary_csv_path}")
    if proc_report.returncode != 0:
        raise MCDCFailedException("CSV report generation failed")

    # --- Load CSV and return raw data ---
    if not os.path.exists(summary_csv_path):
        raise MCDCFailedException(f"summary.csv missing at {summary_csv_path}")

    df = pd.read_csv(summary_csv_path)

    result: Dict[str, object] = {
        "bug_id": bug_id,
        "test_class": test_class_fqn,
        "summary_csv_path": summary_csv_path,
        "summary_csv": df,
    }
    dbg(f"FINAL_RESULT_KEYS={list(result.keys())}")

    # --- Post-run cleanup: remove all CodeCover containers (.tsc) ---
    try:
        for name in os.listdir(mcdc_report_dir):
            if name.endswith(".tsc"):
                tsc_path = os.path.join(mcdc_report_dir, name)
                try:
                    os.remove(tsc_path)
                    dbg(f"Removed TSC after run: {tsc_path}")
                except OSError as exc:
                    dbg(f"WARNING: failed to remove TSC after run {tsc_path}: {exc}")
    except Exception as exc:
        dbg(f"WARNING: exception while cleaning up TSC files after run: {exc}")

    return result




def _canonicalize_type(t: str) -> str:
    """
    Normalize a Java type for comparison:

      Input examples it should handle:
        'java.lang.String'
        'String'
        'final String'
        '@Nullable String'
        'List<String>'
        'java.util.Map<String, Integer>'
        'String[]'
        'String...'
        'java.lang.String toolTipText'

      Normalization:
        - strip annotations (@Nullable, @NotNull(...), etc.)
        - strip 'final'
        - if there is a trailing variable name, drop it
        - drop generics: List<String> -> List
        - drop package: java.lang.String -> String
        - normalize varargs/arrays -> Type[], Type[][]
        - map wrapper types to primitives for matching (Integer -> int, Boolean -> boolean, etc.)
    """
    if t is None:
        return ""

    t = t.strip()
    if not t:
        return t

    # Drop annotations
    t = re.sub(r"@\w+(?:\([^)]*\))?\s*", "", t)
    # Drop 'final'
    t = re.sub(r"\bfinal\b\s*", "", t)
    t = t.strip()

    # If user accidentally passed 'Type name', drop the name
    m = re.match(r"(.+?)\s+[A-Za-z_][A-Za-z0-9_]*$", t)
    if m:
        t = m.group(1).strip()

    # Remove generic <...> parts
    res = []
    depth = 0
    for ch in t:
        if ch == "<":
            depth += 1
        elif ch == ">":
            if depth > 0:
                depth -= 1
        elif depth == 0:
            res.append(ch)
    t = "".join(res).strip()

    # Handle arrays / varargs
    array_dims = 0
    while t.endswith("..."):
        array_dims += 1
        t = t[:-3].strip()
    while t.endswith("[]"):
        array_dims += 1
        t = t[:-2].strip()

    # Remove package qualifiers
    if "." in t:
        base = t.split(".")[-1]
    else:
        base = t

    # Map wrappers / synonyms to canonical primitive names
    primitive_map = {
        "byte": "byte",
        "short": "short",
        "int": "int",
        "integer": "int",      # Integer -> int
        "long": "long",
        "float": "float",
        "double": "double",
        "char": "char",
        "character": "char",   # Character -> char
        "boolean": "boolean",
        "bool": "boolean",     # just in case
    }
    base_lower = base.lower()
    if base_lower in primitive_map:
        base = primitive_map[base_lower]

    return base + ("[]" * array_dims)


def _split_params(param_str: str) -> List[str]:
    """
    Split a parameter list 'A a, Map<String, Integer> b' into
    ['A a', 'Map<String, Integer> b'], handling commas inside generics.
    """
    param_str = param_str.strip()
    if not param_str:
        return []

    parts = []
    buf = []
    depth = 0
    for ch in param_str:
        if ch == "<":
            depth += 1
        elif ch == ">":
            if depth > 0:
                depth -= 1
        elif ch == "," and depth == 0:
            part = "".join(buf).strip()
            if part:
                parts.append(part)
            buf = []
            continue
        buf.append(ch)
    last = "".join(buf).strip()
    if last:
        parts.append(last)
    return parts


def _parse_row_param_types(param_str: str) -> List[str]:
    """
    Given the '(T1 n1, T2 n2)' part from CodeCover 'item' column,
    return a list of canonicalized type names, e.g. ['String'].
    """
    if not param_str.strip():
        return []

    raw_params = _split_params(param_str)
    types: List[str] = []

    for p in raw_params:
        p = p.strip()
        if not p:
            continue

        # Drop annotations like @Nullable, @NotNull(...)
        p = re.sub(r"@\w+(?:\([^)]*\))?\s*", "", p)
        # Drop 'final' keyword
        p = re.sub(r"\bfinal\b\s*", "", p)
        p = p.strip()

        # Separate type from variable name: greedy type + last identifier
        m = re.match(r"(.+?)\s+[A-Za-z_][A-Za-z0-9_]*$", p)
        if m:
            type_str = m.group(1).strip()
        else:
            # If we can't parse, treat whole thing as type
            type_str = p

        types.append(_canonicalize_type(type_str))

    return types


def get_method_strict_condition_coverage(
    mcdc_result: dict,
    method_signature: str,
    param_types: Tuple[str, ...],
    debug: bool = False,
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """
    Find strict condition coverage for a method with a given signature.

    method_signature example:
        'org.jfree.chart.util.ShapeUtilities.equal'

    Behavior:

      1) Only consider rows with type=='method'.

      2) For each such row, parse method_name from 'item' and read 'package'.
         A row is considered to match the *method signature* if:

             - row_method_name == method_name AND
             - ANY of the following holds:
                 * package == class_fqn
                 * f"{package}.{row_method_name}" == method_signature
                 * package == method_signature
                 * package == f"{class_fqn}.{row_method_name}"

         If no rows match the signature → (None, None, None).

      3) If exactly 1 row matches the signature:
             use its strict condition covered/total.

      4) If >1 rows match the signature:
             - try to further narrow by parameter types
               (canonicalized + case-insensitive).
             - if at least one row matches param types → aggregate those.
             - otherwise aggregate all rows with this signature.

      5) Aggregation:
             covered = sum(covered_i)
             total   = sum(total_i)
             ratio   = 1.0 if total == 0 else covered / total
    """
    df: pd.DataFrame = mcdc_result["summary_csv"]

    cov_col = "Strict Condition Coverage covered"
    if cov_col not in df.columns:
        if debug:
            print("[DEBUG] No 'Strict Condition Coverage covered' column.")
        return None, None, None

    cols = list(df.columns)
    cov_idx = df.columns.get_loc(cov_col)

    # Find the 'total' column that corresponds to Strict Condition (e.g. 'total.3')
    total_col = None
    for i in range(cov_idx + 1, len(cols)):
        if cols[i].startswith("total"):
            total_col = cols[i]
            break
    if total_col is None:
        if debug:
            print("[DEBUG] Could not find a 'total.*' column for Strict Condition.")
        return None, None, None

    # Split method_signature into class FQN and method name
    try:
        class_fqn, method_name = method_signature.rsplit(".", 1)
    except ValueError:
        class_fqn = ""
        method_name = method_signature

    target_param_types = [_canonicalize_type(t).lower() for t in param_types]

    if debug:
        print(f"[DEBUG] method_signature={method_signature}")
        print(f"[DEBUG] class_fqn={class_fqn}, method_name={method_name}")
        print(f"[DEBUG] target_param_types={target_param_types}")
        print(f"[DEBUG] cov_col={cov_col}, total_col={total_col}")

    def _row_matches_signature(pkg_val: str, row_method_name: str) -> bool:
        """Return True if this row represents the same method signature."""
        if row_method_name != method_name:
            return False

        if not pkg_val:
            # Only match bare method names if the signature has no class part
            return class_fqn == ""

        # Case 1: package is exactly the class FQN
        if pkg_val == class_fqn:
            return True

        # Case 2: package + method_name equals the signature
        if f"{pkg_val}.{row_method_name}" == method_signature:
            return True

        # Case 3: package is already the full method signature
        if pkg_val == method_signature:
            return True

        # Case 4: package itself looks like 'class_fqn.method_name'
        if "." in pkg_val:
            base, tail = pkg_val.rsplit(".", 1)
            if tail == row_method_name and base == class_fqn:
                return True

        return False

    # --- Step 1: collect rows that match the method signature exactly ---
    candidates: List[dict] = []

    for _, row in df.iterrows():
        row_type = str(row.get("type", "") or "").strip().lower()
        if row_type != "method":
            continue

        pkg_val = str(row.get("package", "") or "").strip()
        item = str(row.get("item", "") or "").strip()
        if not item:
            continue

        po = item.find("(")
        pc = item.rfind(")")
        if po == -1 or pc == -1 or pc < po:
            continue

        prefix = item[:po].strip()
        tokens = prefix.split()
        if not tokens:
            continue
        row_method_name = tokens[-1]

        if not _row_matches_signature(pkg_val, row_method_name):
            continue

        # Row matches the method signature; parse coverage
        try:
            covered = float(row[cov_col])
            total = float(row[total_col])
        except Exception:
            if debug:
                print("[DEBUG] Could not parse covered/total for row:", item)
            continue

        params_str = item[po + 1 : pc].strip()
        row_param_types = _parse_row_param_types(params_str)
        row_param_types_norm = [t.lower() for t in row_param_types]

        candidates.append(
            {
                "covered": covered,
                "total": total,
                "item": item,
                "pkg": pkg_val,
                "row_param_types": row_param_types,
                "row_param_types_norm": row_param_types_norm,
            }
        )

    if not candidates:
        if debug:
            print(
                "[DEBUG] No rows with type=='method' and signature==",
                method_signature,
            )
        return None, None, None

    if debug:
        print(f"[DEBUG] Found {len(candidates)} row(s) for exact signature.")

    # --- Step 2: if exactly one row, use it directly ---
    if len(candidates) == 1:
        c = candidates[0]
        covered = c["covered"]
        total = c["total"]
        ratio = 1.0 if total == 0 else covered / total
        if debug:
            print("[DEBUG] Only one row; using it directly.")
            print(
                f"[DEBUG] item={c['item']}, covered={covered}, total={total}, ratio={ratio}"
            )
        return covered, total, ratio

    # --- Step 3: multiple rows for this signature ---
    # Try to disambiguate by parameter types first.
    param_matches = []
    if target_param_types:
        for c in candidates:
            if c["row_param_types_norm"] == target_param_types:
                param_matches.append(c)

    if param_matches:
        rows_to_use = param_matches
        if debug:
            print(
                f"[DEBUG] Multiple rows for signature; "
                f"{len(param_matches)} match param types."
            )
    else:
        rows_to_use = candidates
        if debug:
            print(
                "[DEBUG] Multiple rows for signature but none match param types; "
                "aggregating all rows for this signature."
            )

    total_covered = sum(c["covered"] for c in rows_to_use)
    total_total = sum(c["total"] for c in rows_to_use)
    ratio = 1.0 if total_total == 0 else total_covered / total_total

    if debug:
        print(f"[DEBUG] Aggregated over {len(rows_to_use)} row(s).")
        for c in rows_to_use[:20]:
            print("  item:", c["item"])
            print("    row_param_types:", c["row_param_types"])
            print("    cov/total:", c["covered"], c["total"])
        print(
            f"[DEBUG] FINAL covered={total_covered}, total={total_total}, ratio={ratio}"
        )

    return total_covered, total_total, ratio




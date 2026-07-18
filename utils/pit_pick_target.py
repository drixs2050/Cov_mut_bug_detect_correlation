#!/usr/bin/env python3
import argparse, subprocess, sys, re
from typing import List, Set

def sh(cmd: List[str], cwd: str) -> List[str]:
    try:
        out = subprocess.check_output(cmd, cwd=cwd, text=True, stderr=subprocess.DEVNULL)
        return [l.strip() for l in out.splitlines() if l.strip()]
    except Exception:
        return []

def get_prop(prop: str, workdir: str) -> List[str]:
    return sh(["defects4j", "export", "-p", prop, "-w", workdir], workdir)

def camel_tokens(s: str):
    return [t.lower() for t in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", s)]

def test_base_name(test_fqtn: str) -> str:
    name = test_fqtn.split(".")[-1]
    return re.sub(r"(Parameterized)?(IT|ITest|TestCase|Tests|Test)\d*$", "", name)

def pkg_of(fqcn: str) -> str:
    parts = fqcn.split(".")
    return ".".join(parts[:-1])

def common_pkg_depth(a: str, b: str) -> int:
    as_ = a.split("."); bs_ = b.split(".")
    i = 0
    for x, y in zip(as_, bs_):
        if x != y: break
        i += 1
    return i

def levenshtein(a: str, b: str) -> int:
    la, lb = len(a), len(b)
    if la == 0: return lb
    if lb == 0: return la
    prev = list(range(lb + 1))
    cur = [0] * (lb + 1)
    for i in range(1, la + 1):
        cur[0] = i
        ca = a[i - 1]
        for j in range(1, lb + 1):
            cb = b[j - 1]
            cost = 0 if ca == cb else 1
            cur[j] = min(cur[j-1] + 1, prev[j] + 1, prev[j-1] + cost)
        prev, cur = cur, prev
    return prev[lb]

def jaccard(a: set, b: set) -> float:
    if not a and not b: return 0.0
    inter = len(a & b); union = len(a | b)
    return 0.0 if union == 0 else inter / union

def score_candidate(cand: str, test_fqtn: str, base: str, relevant: Set[str]) -> float:
    base_c = cand.split(".")[-1]
    pkg_c  = pkg_of(cand)
    pkg_t  = pkg_of(test_fqtn)
    s = 0.0
    if base_c == base: s += 100.0
    if base in base_c or base_c in base: s += 40.0
    s += 8.0 * common_pkg_depth(pkg_c, pkg_t)
    toks_b = set(camel_tokens(base))
    toks_c = set(camel_tokens(base_c))
    s += 30.0 * jaccard(toks_b, toks_c)
    denom = max(1, max(len(base), len(base_c)))
    s += 30.0 * (1.0 - (levenshtein(base.lower(), base_c.lower()) / denom))
    if re.search(r"(Util|Utils|Helper|Base)$", base_c): s -= 10.0
    if cand in relevant: s += 20.0
    return s

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", required=True)
    ap.add_argument("--test")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    modified = get_prop("classes.modified", args.workdir)
    if not modified:
        print("", end=""); return

    if args.test:
        test = args.test.strip()
    else:
        tests = get_prop("tests.trigger", args.workdir) or get_prop("tests.relevant", args.workdir)
        test = (tests[0].split("::")[0] if tests else "")

    if not test:
        print(modified[0]); return

    relevant = set(get_prop("classes.relevant", args.workdir))
    base = test_base_name(test)

    scored = [(score_candidate(c, test, base, relevant), c) for c in modified]
    scored.sort(reverse=True)
    if args.debug:
        sys.stderr.write(f"[pit_pick_target] test={test}  base={base}\n")
        for i, (s, c) in enumerate(scored[:10], 1):
            sys.stderr.write(f"{i:2d}. {s:8.3f}  {c}\n")

    print(scored[0][1])

if __name__ == "__main__":
    main()

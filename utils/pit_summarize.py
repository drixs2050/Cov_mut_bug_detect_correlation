#!/usr/bin/env python3
# /path/to/repo/utils/pit_summarize.py
import argparse, os, re, sys
from typing import Optional, Tuple

def read_text(p: str) -> str:
    with open(p, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()

def find_index_html(path: str) -> Optional[str]:
    """Accept either an index.html path or a report directory (with optional timestamp subdir)."""
    if os.path.isfile(path) and os.path.basename(path).lower() == "index.html":
        return path
    if os.path.isdir(path):
        # flat layout
        candidate = os.path.join(path, "index.html")
        if os.path.isfile(candidate):
            return candidate
        # timestamped layout: pick newest subdir that has index.html
        subs = [os.path.join(path, d) for d in os.listdir(path) if os.path.isdir(os.path.join(path, d))]
        subs.sort(key=lambda p: os.path.getmtime(p), reverse=True)
        for d in subs:
            candidate = os.path.join(d, "index.html")
            if os.path.isfile(candidate):
                return candidate
    return None

def extract_project_summary_block(html: str) -> Optional[str]:
    # Grab the Project Summary table only
    m = re.search(
        r"<h3>\s*Project\s+Summary\s*</h3>.*?<table>(?P<body>.*?)</table>",
        html, flags=re.IGNORECASE | re.DOTALL
    )
    return m.group("body") if m else None

def parse_legend_pairs(html_fragment: str) -> Tuple[Optional[Tuple[int,int]], Optional[Tuple[int,int]], Optional[Tuple[int,int]]]:
    """
    Returns tuples for (line_cov, mutation_cov, test_strength), each as (num, den),
    or None if not found. Assumes PIT's column order in Project Summary is:
    Number of Classes | Line Coverage | Mutation Coverage | Test Strength
    """
    # All "x/y" legends in the Project Summary row appear as:
    # <div class="coverage_legend">86/1182</div>
    pairs = re.findall(r'class="coverage_legend">\s*([0-9]+)\s*/\s*([0-9]+)\s*<', html_fragment)
    if len(pairs) >= 3:
        # Index 0: line coverage; 1: mutation coverage; 2: test strength
        def to_pair(t): return (int(t[0]), int(t[1]))
        line_cov = to_pair(pairs[0])
        mut_cov  = to_pair(pairs[1])
        strength = to_pair(pairs[2])
        return line_cov, mut_cov, strength
    # Fallback: try to identify by nearby header labels (robust to column reordering)
    # Build a tiny map: header -> first legend after its <th>
    headers = {}
    cols = re.split(r"</?tr[^>]*>", html_fragment, flags=re.IGNORECASE)
    # Expect one header row then one body row
    if len(cols) >= 3:
        thead = re.search(r"<thead>(.*?)</thead>", html_fragment, flags=re.IGNORECASE|re.DOTALL)
        tbody = re.search(r"<tbody>(.*?)</tbody>", html_fragment, flags=re.IGNORECASE|re.DOTALL)
        if thead and tbody:
            ths = re.findall(r"<th[^>]*>(.*?)</th>", thead.group(1), flags=re.IGNORECASE|re.DOTALL)
            tds = re.findall(r"<td[^>]*>(.*?)</td>", tbody.group(1), flags=re.IGNORECASE|re.DOTALL)
            # Normalize headers
            ths = [re.sub(r"\s+", " ", re.sub("<.*?>", "", h, flags=re.DOTALL)).strip().lower() for h in ths]
            # Map headers to the first x/y legend within corresponding <td>
            mapping = {}
            for i, td in enumerate(tds):
                m = re.search(r'coverage_legend">\s*([0-9]+)\s*/\s*([0-9]+)\s*<', td)
                if i < len(ths) and m:
                    mapping[ths[i]] = (int(m.group(1)), int(m.group(2)))
            line_cov  = mapping.get("line coverage")
            mut_cov   = mapping.get("mutation coverage")
            strength  = mapping.get("test strength")
            return line_cov, mut_cov, strength
    return None, None, None

def summarize_from_html(index_html_path: str) -> Optional[str]:
    html = read_text(index_html_path)
    block = extract_project_summary_block(html)
    if not block:
        return None
    line_cov, mut_cov, strength = parse_legend_pairs(block)
    if not mut_cov or not strength:
        return None

    killed, total = mut_cov
    covered = strength[1]  # denominator of Test Strength = covered mutations
    survivors = max(0, covered - killed)
    pct = 0.0 if total == 0 else (100.0 * killed / total)
    return f"MutationScore: {pct:.6f}%  (killed={killed} / total={total})  survivors={survivors}"

def main():
    ap = argparse.ArgumentParser(description="Summarize PIT results from HTML index.")
    ap.add_argument("--html", help="Path to index.html OR to the PIT report directory (auto-detects index.html).", required=True)
    ap.add_argument("--project", help="(Optional) tag for diagnostics; does not affect output format.", default="")
    args = ap.parse_args()

    index_path = find_index_html(args.html)
    if not index_path or not os.path.isfile(index_path):
        # No output on failure (keeps batch sed parsers happy)
        return 0

    line = summarize_from_html(index_path)
    if line:
        print(line)
    # else: silent failure for easy piping

    return 0

if __name__ == "__main__":
    sys.exit(main())

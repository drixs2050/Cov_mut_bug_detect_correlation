import os
from tree_sitter import Language

d4j_home = "/path/to/defects4j"
d4j_proj_base = f"/path/to/repo/d4j_proj_base"
# output_dir = "data/rq1/results_debug"
output_dir = "data/rq1/results_test"
code_base = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
print(code_base)
output_base_dir = os.path.join(code_base, output_dir)
d4j_command = f"{d4j_home}/framework/bin/defects4j"
python_bin = "python"

# --- CodeCover (MC/DC coverage), PIT (mutation), and JUnit paths ---
# All tools are bundled under utils/, so these resolve relative to the repo.
codecover_lib_dir = os.path.join(
    code_base,
    "utils",
    "codecover",
    "codecover-batch-1.0",
    "lib",
)

codecover_plugins_dir = os.path.join(
    code_base,
    "utils",
    "codecover",
    "codecover-site",
    "eclipse-site1012",
    "plugins",
)

pit_version = "1.21.1"
pit_lib_dir = os.path.join(code_base, "utils", f"pitest-{pit_version}")

# JUnit 4.13.2 + Hamcrest 1.3 (same as utils/bin/pit default)
junit_run_cp = ":".join(
    [
        os.path.join(code_base, "utils", "junit", "junit-4.13.2.jar"),
        os.path.join(code_base, "utils", "junit", "hamcrest-core-1.3.jar"),
    ]
)

Language.build_library(
    os.path.join(code_base, "data/build/java.so"),
    [os.path.join(code_base, "data/tree-sitter-java")],
)
JAVA_LANGUAGE = Language(os.path.join(code_base,'data/build/java.so'), 'java')

RES_FILE=f"{code_base}/data/outputs/deepseek-coder-6.7b-instruct_comment_extend_full.jsonl"
TMP_FOLDER=f"{code_base}/data/tmp"
GRANULARITY = 'method'
OUTPUT_FILE = f'{code_base}/example.jsonl'


proxy_host = None
proxy_port = None
proxy_username = None
proxy_password = None

projects = [
    "JxPath",
    "Cli",
    "Math",
    "Csv",
    "Compress",
    "JacksonDatabind",
    "Time",
    "Collections",
    "JacksonXml",
    # "Mockito",
    "JacksonCore",
    "Lang",
    "Jsoup",
    "Chart",
    "Gson",
    "Closure",
    "Codec",
]

target_models = [
    # "WizardCoder-Python-34B-V1.0",
    # "CodeLlama-7b-hf",
    # "CodeLlama-7b-Instruct-hf",
    # "CodeLlama-13b-hf",
    # "CodeLlama-13b-Instruct-hf",
    # "CodeLlama-34b-hf",
    # "CodeLlama-34b-Instruct",
    # "deepseek-coder-6.7b-instruct",
    # "deepseek-coder-33b-instruct",
    # "Phind-CodeLlama-34B-v2",
    # "starchat-beta",
    # "WizardCoder-15B-V1.0"，
    "chatgpt"
]

formats = [
    "comment",
    # 'natural'
]

strategies = [
    'generation',
    # "extend"
]

ablations = [
    "full",
    # 'no_param',
    # 'no_param_constructor',
    # 'no_class_constructor',
    # 'no_class_fields',
    # 'no_class_other_methods'
]

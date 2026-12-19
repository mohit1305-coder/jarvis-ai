import ast
import base64
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from app.core.config import get_settings

BLOCKED_IMPORTS = {
    "subprocess",
    "shutil",
    "ctypes",
    "socket",
    "urllib",
    "http",
    "ftplib",
    "smtplib",
    "telnetlib",
    "paramiko",
    "winreg",
    "msvcrt",
    "multiprocessing",
    "pty",
    "resource",
}

BLOCKED_CALLS = {"eval", "exec", "compile", "__import__", "system", "popen", "remove", "unlink", "rmdir"}

DANGEROUS_SHELL_PATTERNS = [
    re.compile(r"(?i)\brm\s+-rf\s+(/|\\|[a-z]:)"),
    re.compile(r"(?i)\bformat\s+[a-z]:"),
    re.compile(r"(?i)\bdel\s+/[sqf]"),
    re.compile(r"(?i)\brd\s+/s"),
    re.compile(r"(?i)\bremove-item\b.*-recurse"),
    re.compile(r"(?i)\breg\s+(delete|add)\b"),
    re.compile(r"(?i)\bshutdown\b|\brestart-computer\b"),
    re.compile(r"(?i)\bcurl\b.*\|\s*(sh|bash|pwsh|powershell)"),
    re.compile(r"(?i)\binvoke-expression\b|\biex\b"),
    re.compile(r"(?i)\bdrop\s+(table|database)\b"),
    re.compile(r"(?i)\bgit\s+push\s+--force\b"),
]

ALLOWED_DEV_BINARIES = {"npm", "npm.cmd", "npx", "npx.cmd", "node", "python", "pip", "git", "pytest"}


def validate_shell_command(argv: List[str]) -> Tuple[bool, str, bool]:
    """
    Validates a command argument list (never raw shell string).
    Returns: (allowed, reason, requires_approval)
    """
    if not argv or not isinstance(argv, list):
        return False, "Empty or invalid command arguments.", True

    binary = Path(argv[0]).name.lower()
    joined = " ".join(argv)

    for pat in DANGEROUS_SHELL_PATTERNS:
        if pat.search(joined):
            return False, f"Blocked dangerous command pattern matching {pat.pattern}", True

    if binary not in ALLOWED_DEV_BINARIES:
        return False, f"Binary '{binary}' is not in the JARVIS allowlist.", True

    # Commands needing explicit user confirmation
    if binary == "git" and len(argv) > 1 and argv[1] in ("push", "reset", "clean", "rebase"):
        return True, f"git {argv[1]} modifies repository history or remote state.", True
    if binary in ("npm", "npm.cmd") and len(argv) > 1 and argv[1] in ("publish", "unpublish"):
        return True, "Publishing packages requires approval.", True
    return True, "Allowlisted safe development command.", False


def validate_python_ast(code: str) -> Tuple[bool, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return False, f"Syntax error on line {exc.lineno}: {exc.msg}"

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_IMPORTS:
                    return False, f"Import '{root}' is blocked inside the sandbox."
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in BLOCKED_IMPORTS:
                return False, f"Import from '{root}' is blocked inside the sandbox."
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in BLOCKED_CALLS:
                return False, f"Call to '{node.func.id}()' is blocked inside the sandbox."
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("system", "popen", "rmtree", "remove", "unlink"):
                return False, f"Attribute call '.{node.func.attr}()' is blocked inside the sandbox."
    return True, ""


def run_sandboxed_python(
    code: str,
    dataset_path: Optional[Path] = None,
    timeout_seconds: Optional[int] = None,
) -> Dict:
    """Executes Python code in an isolated temp directory with AST filtering, stripped env, and hard timeout."""
    ok, err = validate_python_ast(code)
    if not ok:
        return {
            "ok": False,
            "stdout": "",
            "stderr": err,
            "charts": [],
            "execution_mode": "blocked_by_ast_guard",
            "duration_ms": 0,
        }

    settings = get_settings()
    timeout = min(timeout_seconds or settings.jarvis_code_timeout_seconds, 30)
    work_dir = Path(tempfile.mkdtemp(prefix="jarvis_py_"))
    started = time.time()

    try:
        dataset_note = ""
        if dataset_path and dataset_path.exists():
            dst = work_dir / dataset_path.name
            shutil.copy2(dataset_path, dst)
            dataset_note = f"DATASET_PATH = r'{dst.as_posix()}'\n"

        wrapper = (
            "import os, warnings\n"
            "warnings.filterwarnings('ignore')\n"
            "os.environ.setdefault('MPLBACKEND', 'Agg')\n"
            f"{dataset_note}"
            "try:\n"
            "    import matplotlib\n"
            "    matplotlib.use('Agg')\n"
            "except Exception:\n"
            "    pass\n\n"
            + code
            + "\n\ntry:\n"
            "    import matplotlib.pyplot as _plt\n"
            "    for _i, _num in enumerate(_plt.get_fignums()):\n"
            "        _fig = _plt.figure(_num)\n"
            "        _fig.savefig(f'__jarvis_chart_{_i}.png', dpi=120, bbox_inches='tight')\n"
            "except Exception:\n"
            "    pass\n"
        )
        script_path = work_dir / "main.py"
        script_path.write_text(wrapper, encoding="utf-8")

        safe_env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
            "TEMP": str(work_dir),
            "TMP": str(work_dir),
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONIOENCODING": "utf-8",
            "MPLCONFIGDIR": str(work_dir),
        }

        proc = subprocess.run(
            [sys.executable, "-I", "-S", str(script_path)] if False else [sys.executable, "-I", str(script_path)],
            cwd=str(work_dir),
            env=safe_env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        stdout = (proc.stdout or "")[:20000]
        stderr = (proc.stderr or "")[:10000]
        charts: List[dict] = []
        for png in sorted(work_dir.glob("__jarvis_chart_*.png"))[:5]:
            if png.stat().st_size <= 3_000_000:
                charts.append(
                    {
                        "name": png.name,
                        "mime_type": "image/png",
                        "data_base64": base64.b64encode(png.read_bytes()).decode("ascii"),
                    }
                )
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "charts": charts,
            "execution_mode": "isolated_subprocess_ast_guarded",
            "duration_ms": int((time.time() - started) * 1000),
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "exit_code": -1,
            "stdout": "",
            "stderr": f"Execution timed out after {timeout}s.",
            "charts": [],
            "execution_mode": "isolated_subprocess_ast_guarded",
            "duration_ms": int((time.time() - started) * 1000),
        }
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

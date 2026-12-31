"""Start a loopback-only Streamlit app with a new, disposable SQLite workspace."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen


def main():
    scripts = Path("docs/audit_artifacts")
    parent = Path(".v31")
    parent.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=parent, prefix="browser-")).resolve()
    print(f"Browser logs and downloaded reports in {root}", flush=True)
    env = dict(os.environ, PYTHONUTF8="1", AOI_AUDIT=str(root))
    command = [
        sys.executable, "-m", "streamlit", "run", str(scripts / "run_v3_audit_app.py"),
        "--server.headless=true", "--server.address=127.0.0.1", "--server.port=18533",
        "--server.fileWatcherType=none",
    ]
    with (root / "server.log").open("w") as server_log, (root / "ui.log").open("w") as ui_log:
        server = subprocess.Popen(command, env=env, stdout=server_log, stderr=subprocess.STDOUT)
        try:
            for _ in range(60):
                time.sleep(.5)
                if server.poll() is not None:
                    raise RuntimeError(f"Streamlit failed, see {root / 'server.log'}")
                try:
                    with urlopen("http://127.0.0.1:18533/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except OSError:
                    continue
            else:
                raise TimeoutError("Streamlit did not start")
            return subprocess.call([os.environ.get("AOI_BROWSER_PYTHON", sys.executable), "-u", str(scripts / "verify_editor.py")],
                                   env=env, stdout=ui_log, stderr=subprocess.STDOUT)
        finally:
            server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    sys.exit(main())

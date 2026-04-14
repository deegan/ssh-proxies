from __future__ import annotations
import shutil
import sys

from config import load_config
from tunnel import TunnelGroup
from app import ProxyApp

_AUTOSSH_INSTALL = (
    "brew install autossh" if sys.platform == "darwin"
    else "sudo apt install autossh  # or: sudo dnf install autossh"
)


def main() -> None:
    if not shutil.which("autossh"):
        print(f"Error: autossh not found. Install with: {_AUTOSSH_INSTALL}", file=sys.stderr)
        sys.exit(1)

    configs = load_config()
    if not configs:
        print(
            "No tunnel groups configured. Check your config.toml and ~/.ssh/config.",
            file=sys.stderr,
        )
        sys.exit(1)

    tunnels = [TunnelGroup(cfg) for cfg in configs]

    for t in tunnels:
        t.start()

    ProxyApp(tunnels).run()
    # Tunnels keep running after TUI exits (autossh processes are independent)


if __name__ == "__main__":
    main()

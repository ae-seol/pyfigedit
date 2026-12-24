"""Install the local PyFigEdit MCP bridge through the Codex CLI, without editing its cache."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from pyfigedit import __version__

ROOT = Path(__file__).resolve().parent
MARKET = ROOT / ".pyfigedit" / "marketplace"
SELECTOR = "pyfigedit@pyfigedit-local"
MARK = ROOT / "pyfigedit/static/mark.svg"


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )


def plugin_version():
    fingerprint = hashlib.sha256(
        Path(__file__).read_bytes() + sys.executable.encode() + MARK.read_bytes()
    ).hexdigest()[:12]
    return f"{__version__}+local.{fingerprint}"


def build():
    path = MARKET / "plugins" / "pyfigedit"
    (path / "assets").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(MARK, path / "assets" / MARK.name)
    interface = {
        "displayName": "PyFigEdit",
        "logo": "./assets/mark.svg",
        "composerIcon": "./assets/mark.svg",
        "shortDescription": "Edit local Matplotlib figures",
        "longDescription": "Open a local plot or project for editing, or convert a reviewed Matplotlib script and its data once to a verified Python and SQLite pair.",
        "category": "Scientific Research",
        "defaultPrompt": "Open the current figure in PyFigEdit and give me its local link.",
        "capabilities": ["Interactive"],
    }
    manifest = {
        "name": "pyfigedit",
        "version": plugin_version(),
        "description": interface["longDescription"],
    }
    write(
        path / "plugin.json",
        {
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            **manifest,
            "extensions": {"com.openai": {"interface": interface}},
        },
    )
    # The portable host requires a bare program name. The contained launcher
    # delegates to the verified checkout interpreter without relying on cwd.
    (path / "server.py").write_text(
        "import subprocess\n"
        f"raise SystemExit(subprocess.call([{sys.executable!r}, '-I', '-X', 'utf8', "
        "'-m', 'pyfigedit.desktop', '--mcp']))\n",
        encoding="utf8",
    )
    server = {
        "type": "stdio",
        "command": "python"
        if sys.platform == "win32" or not shutil.which("python3")
        else "python3",
        "args": ["-I", "-X", "utf8", "${PLUGIN_ROOT}/server.py"],
    }
    write(
        path / "mcp.json",
        {
            "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
            "mcpServers": {"pyfigedit": server},
        },
    )
    write(
        path / ".codex-plugin" / "plugin.json",
        {**manifest, "interface": interface, "mcpServers": "./.mcp.json"},
    )
    write(path / ".mcp.json", {"mcpServers": {"pyfigedit": server}})
    write(
        MARKET / ".agents" / "plugins" / "marketplace.json",
        {
            "name": "pyfigedit-local",
            "interface": {"displayName": "PyFigEdit local"},
            "plugins": [
                {
                    "name": "pyfigedit",
                    "source": {"source": "local", "path": "./plugins/pyfigedit"},
                    "policy": {
                        "installation": "AVAILABLE",
                        "authentication": "ON_INSTALL",
                    },
                    "category": "Scientific Research",
                }
            ],
        },
    )
    return path


def check_server():
    plugin = MARKET / "plugins" / "pyfigedit"
    server = json.loads((plugin / "mcp.json").read_text(encoding="utf8"))["mcpServers"][
        "pyfigedit"
    ]
    if Path(server["command"]).name != server["command"]:
        raise RuntimeError("Codex requires a bare executable for the plugin launcher.")
    startup = [
        server["command"],
        *[s.replace("${PLUGIN_ROOT}", str(plugin)) for s in server["args"]],
    ]
    reqs = [
        (
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "check", "version": "1"},
            },
        ),
        ("tools/list", {}),
        ("tools/call", {"name": "pyfigedit_status", "arguments": {}}),
    ]
    data = "".join(
        json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": p}) + "\n"
        for i, (m, p) in enumerate(reqs)
    )
    out = subprocess.run(
        startup,
        check=True,
        input=data,
        capture_output=True,
        text=True,
        timeout=30,
    )
    hello, listing, status = [
        json.loads(line)["result"] for line in out.stdout.splitlines()
    ]
    tools = {t["name"] for t in listing["tools"]}
    if (
        hello["serverInfo"]["version"] != __version__
        or tools != {"pyfigedit_status", "open_figure", "convert_figure"}
        or json.loads(status["content"][0]["text"])["version"] != __version__
    ):
        raise RuntimeError("MCP health check failed")
    print("Verified PyFigEdit MCP tools and status.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    flags = parser.parse_args()
    if not flags.check:
        build()
    check_server()
    codex = shutil.which("codex")
    if not codex:
        paths = sorted((Path.home() / ".local" / "bin").glob("codex*"))
        paths.extend(
            (Path.home() / "AppData" / "Local" / "OpenAI" / "Codex" / "bin").glob(
                "**/codex.exe"
            )
        )
        codex = next(
            (str(x) for x in paths if x.is_file() and x.name in ("codex", "codex.exe")),
            None,
        )
    if not codex:
        parser.error(
            "Install Codex CLI to enable the local plugin. The Python editor and skill are ready."
        )

    def command(*args):
        proc = subprocess.run(
            [codex, "plugin", *args, "--json"],
            check=False,
            text=True,
            capture_output=True,
            encoding="utf8",
            errors="replace",
            timeout=90,
        )
        if proc.returncode:
            raise RuntimeError(proc.stderr[-1500:] or proc.stdout[-1500:])
        return json.loads(proc.stdout)

    if not flags.check:
        command("marketplace", "add", str(MARKET))
        command("add", SELECTOR)
    listing = command("list", "--marketplace", "pyfigedit-local")
    if not any(
        row.get("pluginId") == SELECTOR
        and row.get("installed")
        and row.get("enabled")
        and row.get("version") == plugin_version()
        for row in listing.get("installed", [])
    ):
        raise RuntimeError("Plugin registration not confirmed. Run codex plugin list.")
    print(
        f"Verified {SELECTOR}. Start a new Codex chat. Restart Codex if the tools are missing."
    )


if __name__ == "__main__":
    main()

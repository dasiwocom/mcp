# Local Codex setup and sharing

Run this Proteus 8.6 fork from its own checkout. The original project's URL identifies the upstream source.

## Local install

Install Proteus 8.6 SP2, Python 3.10+, and `uv`. Clone or copy this repository to a stable path, then run from PowerShell.

```powershell
uv run --directory 'C:\path\to\proteus-mcp-8.6' proteus-mcp doctor
```

For a local Codex connection, add this block to `%USERPROFILE%\.codex\config.toml`, replacing the example path with the actual checkout path. Preserve other existing settings in that file:

```toml
[mcp_servers.proteus]
command = "uv"
args = ["run", "--directory", "C:\\path\\to\\proteus-mcp-8.6", "proteus-mcp"]
startup_timeout_sec = 30
```

Restart Codex (or restart the MCP server from Codex Settings > MCP servers). Verify the server is listed and its tools include `schematic_import_device`, `model_dependencies`, `schematic_repair_model_dependencies`, `schematic_move_many`, and `schematic_arrange`. This server is local stdio: Proteus and its libraries stay on the Windows machine. The connected Codex host must be the same machine where Proteus is installed.

The desktop app and Codex CLI use the host's Codex MCP configuration; the official guide also supports adding an stdio command in Settings > MCP servers. See [OpenAI's MCP configuration guide](https://learn.chatgpt.com/docs/extend/mcp#connect-codex-to-an-mcp-server).

## Client-independent checks

Start the MCP server with `uv run --directory <checkout> proteus-mcp`, using a standard MCP stdio client. It should advertise the existing Proteus tools plus `schematic_import_device`, `model_dependencies`, `schematic_repair_model_dependencies`, `schematic_move_many`, and `schematic_arrange`. Start the project editing tools only on workspace copies; the server uses its own `work/projects` directory. File-level schematic edits maintain the CCT000 MDF table, and the repair tool can update older workspace copies.

For a release intended for other users:

1. Make the fork available in a repository or release archive, retaining `LICENSE` and `NOTICE.md`.
2. Document the exact supported Proteus build and the installation path.
3. Test on a clean Windows account with Proteus 8.6 SP2, and validate imports through Proteus's native netlist compiler.
4. Package the project and reproducible evidence. Do not include proprietary Proteus libraries or MASM binaries.

A server that modifies the local project file is not a cloud service. A user must install it locally and grant that MCP process access to the project folder and Proteus installation.

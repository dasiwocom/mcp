"""Build, verify, and export a resistor divider from a user-provided blank Proteus project."""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
from uuid import uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(source: Path, destination: Path) -> None:
    project = f"divider_{uuid4().hex[:8]}"
    env = {key: value for key, value in os.environ.items()
           if key.startswith("PROTEUS_MCP_") or key in {"PROTEUS_DIR", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE"}}
    params = StdioServerParameters(command=sys.executable, args=["-X", "utf8", "-m", "proteus_mcp"], env=env)
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as session:
            await session.initialize()

            async def call(tool, **args):
                result = await session.call_tool(tool, args)
                response = result.model_dump(by_alias=True)
                if response.get("isError"):
                    raise RuntimeError(f"{tool}: {result.content[0].text}")
                structured = response.get("structuredContent")
                if isinstance(structured, dict) and set(structured) == {"result"}:
                    return structured["result"]
                if not result.content:
                    return None
                return json.loads(result.content[0].text)

            await call("project_open", path=str(source), name=project)
            if await call("schematic_components", project=project):
                raise ValueError("Save a separate blank Schematic Capture project and pass its path.")
            for ref, x in (("R1", -14), ("R2", 14)):
                await call("schematic_import_device", project=project, device="RES", ref=ref,
                           x_grid=x, y_grid=0, value="10k", library_name="DEVICE")
            a, b = "R1.2", "R2.1"
            await call("schematic_connect", project=project, a=a, b=b)
            await call("schematic_add_terminal", project=project, pin="R1.1", net="VCC")
            await call("schematic_add_terminal", project=project, pin="R2.2", net="GND")
            check = await call("schematic_check", project=project, required_connections=[{"a": a, "b": b}])
            if check["required_connections"][0]["status"] != "drawn":
                raise RuntimeError(f"Expected a continuous wire between {a} and {b}")

            await call("proteus_launch", project=project)
            try:
                net = await call("net_of", ref="R1", pin="2")
                if set(net["members"]) != {a, b}:
                    raise RuntimeError(f"Proteus reported unexpected net membership: {net}")
                state = await call("sim_start", wait_seconds=1)
                if state["state"] != "running":
                    raise RuntimeError(f"Simulation did not enter running state: {state['state']}")
            finally:
                await call("proteus_close")
            exported = await call("project_export", project=project, dest=str(destination))
            print(json.dumps({"native_net": net, "simulation": state["state"], **exported}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blank_project", type=Path)
    parser.add_argument("output_project", type=Path)
    args = parser.parse_args()
    source, destination = args.blank_project.resolve(), args.output_project.resolve()
    if destination.exists() or destination.suffix.lower() != ".pdsprj":
        parser.error("Use a new output path ending in .pdsprj.")
    asyncio.run(run(source, destination))


if __name__ == "__main__":
    main()

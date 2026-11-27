# File-level device import (Proteus 8.6)

`schematic_import_device` adds a supported device without opening Pick Devices, clicking the canvas, or moving the mouse. It copies the exact device definition from the installed Proteus library into the project-local embedded library, constructs an unconnected component instance, and saves the project. As with other file-level schematic saves, it also adds the component's simulator MDF dependency to the project's `CCT000` table. It operates on a workspace copy; keep Proteus closed on that project while editing.

For a project created or edited before this dependency handling was added, close Proteus and call `schematic_repair_model_dependencies(project)` on its workspace copy. That tool reads model references from `ROOT.DSN` and `ROOT.CDB` and only updates the CCT000 model list. Run a native simulation afterward to confirm the linker can load them.

This is specific to Proteus 8.6 project format (`FILEVER 814`, tested on 8.6 SP2 build 23525). It does not modify the installed library files or `ROOT.CDB`. After import, use Proteus's own netlist compiler to validate the design before running simulation.

## Workflow

1. Use `library_search(query=...)` to find the exact device and its library. Duplicate names are common; pass `library_name` to disambiguate.
2. Close Proteus if it has this project open. Ensure the requested reference is the next free native annotation for that device prefix; e.g. if the next free resistor is `R1`, request `R1`.
3. Call `schematic_import_device(project, device, ref, x_grid, y_grid, library_name=...)`. Coordinates are in 0.1-inch grid units. Optional `value` sets the visible value, and `properties` overrides device defaults.
4. Inspect the returned pin list and properties. Wire the pins with the schematic tools, then run `schematic_check` and Proteus `netlist`. Only after successful native compilation proceed to simulation.

Example MCP call:

```json
{
  "project": "GasGuard_McpE2E2",
  "device": "LED-YELLOW",
  "ref": "D1",
  "x_grid": 30,
  "y_grid": 20,
  "library_name": "DEVICE"
}
```

A validated 8.6 MCP end-to-end probe imported `LED-YELLOW` as `D1`, `LM016L` as `LCD1`, and `RES` as `R1` into an isolated project copy. Proteus 8.6's native Netlist Compiler exported the project successfully and included those three devices, LED anode/cathode, the LCD's named pins, resistor pins and model properties. This validates file compatibility and netlist compilation for that example. It does not certify the wiring or behavior of a circuit simulation.

## Boundaries and failure behavior

- Single-unit devices with supported pin layouts and resolvable symbol glyphs are supported. Multi-unit devices, duplicate pin-name layouts, unsupported pin maps, or missing custom symbol graphics are rejected before writing.
- A newly added device is not inserted into `ROOT.CDB`. Proteus assigns references from its own annotation database when compiling. To avoid silent renaming, this importer only permits the next free sequential reference for the device's library prefix and rejects other requested references.
- A device may need model-specific property overrides or dependencies not present in the common Rescap symbol seed. The importer refuses missing graphics; it cannot infer whether every model property is electrically suitable.
- Parts are initially unconnected. This is a placement/import tool, not a schematic autorouter or simulator.
- Back up projects and validate with the native Proteus netlist compiler before simulation. This code has only been verified against Proteus 8.6 SP2 build 23525; do not use it on other major versions without validation.

## Sharing and provenance

The MCP server is based on the MIT-licensed [Xedygen/proteus-mcp](https://github.com/Xedygen/proteus-mcp). The binary library-record parsing/embedded-definition import approach was informed by the MIT-licensed [mahmoud-elghamry/proteus-mcp](https://github.com/mahmoud-elghamry/proteus-mcp); this Proteus 8.6 implementation is a separate adaptation and does not reuse its version-specific FILEVER/CDB v7 assumptions. See `NOTICE.md` for attribution. Do not describe this workspace checkout as an upstream release: sharing it broadly requires publishing or otherwise distributing this fork and documenting the exact supported Proteus build.

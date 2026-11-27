# Release notes

## Proteus 8.6 fork updates

- Project copies and exports preserve relative firmware and ROM paths inside the project directory.
- The native HEX load summary reports each recognized filename, byte count, and device source.
- Temporary log popups opened by the server no longer stay over the schematic after log capture.
- The offline schematic loader rejects project files declaring an unsupported format version.
- `doctor` checks schematic and simulator prerequisites. Use `--with-8086` to require DOSBox and MASM.
- Imported animated devices retain their animation flag. The Proteus 8.6 test case confirmed working
  buttons, potentiometer controls, LED animation, and relay indication.
- Required pin pairs can distinguish continuous wires from label-only connections.
  Low-side relay checks report flyback diode polarity.
- Use the README's local checkout commands to load this fork, and keep both MIT notices when distributing it.

## Local update: Proteus 8.6 CCT model dependencies

- File-level schematic saves now add referenced `MODFILE` and SPICE `MODEL` libraries to `ROOT.DSN`'s
  `CCT000` dependency table.
- Added `schematic_repair_model_dependencies` for older workspace project copies.
- `model_dependencies` now reports MDF references missing from the CCT table.
- CCT parsing/writing was checked against GasGuard and the bundled STM32F103R6 sample; the existing sample
  table remains unchanged, and edited DSN files round-trip through the parser.
- Proteus 8.6.23525 native simulation of the repaired GasGuard project passes the prior MDF-link stage and
  enters `running`. Remaining runtime warnings were observed; firmware behavior is not yet claimed as verified.

The new repair tool is advertised after the local MCP server is reloaded in Codex Settings.

## Local update: coordinated schematic placement

- `schematic_move` now compares a dragged route with a fresh obstacle-avoiding route and chooses the shorter,
  cleaner path when it is meaningfully better.
- Added `schematic_move_many` to apply coordinated layout positions as one transaction and `schematic_arrange`
  to place ordered functional groups in rows or columns; unsafe moves roll back the entire plan.
- On the GasGuard isolated copy, the moved project retained the same Proteus netlist (42 nets, 40 parts), and
  a two-part batch move completed. This verifies connectivity preservation, not a functional firmware run.
- Reload the local MCP server in Codex Settings to expose the new batch and arrange tools.

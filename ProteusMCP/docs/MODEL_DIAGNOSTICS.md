# Proteus model diagnostics

`model_dependencies(project, model_dir?)` compares simulator dependencies with the installed `MODELS` folder
and the project's `CCT000` table in `ROOT.DSN`. It reports loose MDF paths, matching LML/SML text clues,
firmware file paths, and MDF references omitted from the project table. A text clue is not proof that Proteus
can load a model. `native_simulation_required` is always true; only the native linker and runtime can confirm
model behavior. The diagnostic does not make a license verdict.

Proteus 8.6 also stores simulator MDF dependencies in a separate `CCT000` table after the schematic object
data. A file-level edit can preserve a component's `MODFILE` property while omitting the MDF from this table.
The project then may compile its netlist but fail in model linking with `Cannot find model file`, followed by
cascading `Pin ... is not modelled` errors.

This MCP keeps `CCT000` synchronized with component `MODFILE` and SPICE `MODEL` references when saving a
file-level schematic edit. For older workspace copies, call
`schematic_repair_model_dependencies(project)` while Proteus is closed. It changes only the dependency table;
run a native simulation afterward to verify the result.

The CCT reader/writer was checked against the GasGuard project and the bundled STM32F103R6 sample. The sample
with an already-complete table is left byte-for-byte unchanged, and the edited DSN files round-trip through
the local parser.

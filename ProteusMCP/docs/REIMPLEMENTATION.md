# Proteus MCP implementation inventory

| Area | Current implementation | Acceptance before replacing |
|---|---|---|
| MCP entry points and project lifecycle | Existing `server.py` and `__main__.py`. New `project_archive.py` owns container reads and writes. `pdsprj.py` still handles model dependencies, relative assets and legacy firmware metadata | Open a blank or existing file, edit a copy, export, and reopen from a fresh MCP process |
| Proteus desktop control | Existing `gui.py` and portions of `server.py`; local changes include log cleanup, click visibility, and serial pacing | Open, run, pause, resume, stop, and close with native state checks; capture netlist and serial text |
| Electrical validation | Independent SDF parser `netlist.py`, plus `native_connectivity.py` and `wiring_checks.py` | Twelve native SDF exports matched their prior endpoint and power results. Native Proteus startup, connectivity and terminal text were rechecked |
| Placement and wiring | Existing schematic entry points and DSN serialization; new `adaptive_routing.py`, `grid_search.py`, `route_geometry.py`, and `wire_edit.py` cover batch selection, search, geometry, branch insertion and merging | Test pin-to-pin connections, taps, rotations, obstacles, preview, and failure rollback. Compare Proteus netlists before and after |
| Device libraries and project binary formats | Existing `dsn.py`, `cdb.py`, `devices.py`, `library.py`; pre-existing local `importer.py` with later fixes | Compare original/native-saved projects, reopen edits, and verify reference names, animation, and complete connectivity |
| 8086 build and example workflows | Existing `firmware.py`, parts of `paths.py`, and lab scripts | Keep this adapter optional. Validate any independently rewritten build path with original fixtures and native load evidence |

The new search and geometry run without a Proteus project, using integer drawing coordinates, obstacle cells, occupied edges, and legal pin or wire endpoints. The adapter translates decoded DSN geometry and keeps the existing junction write path. Adaptive Warning Light regenerated with all four project archive entries identical to the version verified in native Proteus.

For routing design, [Orthogonal Connector Routing](https://users.monash.edu/~mwybrow/papers/wybrow-gd-2009.pdf) separates obstacle-aware search from arranging neighboring routes. [libavoid's routing parameters](https://www.adaptagrams.org/documentation/classAvoid_1_1Router.html) document why length, bends, crossings, and port direction need distinct costs. Those references informed the boundary between geometry, search, and scoring. This implementation uses the Proteus drawing grid; a visibility graph and shared-corridor spacing are separate experiments to benchmark with the same circuits.

The new project verifier combines drawing checks and native verification into one call. The Windows desktop adapter remains necessary internally, while the MCP client supplies pin assertions and consumes structured results. Compare both endpoint sets and visible topology because an equal native netlist can hide label-only connections. The next migration target is the Windows session lifecycle, followed by DSN/CDB record handling. Preserve upstream notices for remaining derived code and retain replacement evidence.

The original guide's lab-first flow biased agents toward 8086 exercises. The MCP handshake now describes the general schematic workflow and presents lab tools as optional. The unused segment enumeration and direction constant were removed.

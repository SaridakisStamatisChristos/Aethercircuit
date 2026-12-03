# Initial core contract
The master handoff is authoritative. Current implementation uses immutable MSB-first strings (LSB index 0), explicit widths, integer ticks limited to 2^53−1 at JSON boundaries, transport delays and simultaneous batches. The initial implementation is not a complete release.
Registry pin names: a/b/... for gates; out for primary output; sel for mux/tri; d/en/reset/clk for storage; addr/d/we/clk for RAM; op is three bits for ALU (0 ADD,1 SUB,2 AND,3 OR,4 XOR,5 SHL,6 SHR,7 invalid). Reset/enable pins are active high. Unconnected inputs read Z. Logic gates normalize Z except wire/mux/tri. Stored values normalize Z to X. Explicit binary literals must match width; decimal/hex use 0d/0x. CPU architecture will be implemented as a graph, not an interpreter. No license chosen pending owner decision.

## Closure additions
Top-level declared input/inout ports have synthetic independent external driver slots defaulting to Z. Stimulus names are `<top>/@<port>`; all top-level ports expose the same qualified observation aliases. Compiled graph mappings and parameter arrays are read-only. CPU8 projects declare optional `metadata.execution_contract: cpu8-v1`; this is part of design identity and only permits the built-in wire-observation guard. Stable observations are valid through `last_settled_tick`; an intermediate tick requires an explicit debug delta. Terminal failures cannot continue without reset.

## Component reference (v1)
All component widths are explicit (normally 1–256); delay is an integer transport delay. The registry rejects unrecognized parameters. The independent oracles live in tests/test_logic.py, tests/test_closure_components.py and tests/test_final_catalog.py. The compiler supplies named top-level ports and reusable module instances.

| Kind | Inputs / outputs | Semantics and parameters |
|---|---|---|
| switch | out | Initial literal, then explicit tick stimuli; Z preserved. |
| constant | out | Immutable declared initial literal. |
| clock | out | Scalar known initial, high/low durations and phase; lazy edges. |
| probe, led | in | Observe resolved net; no driver. |
| not | a / out | 0↔1, X/Z→X. |
| buf | a / out | Normalizes Z to X. |
| wire | a / out | Preserves all four states. |
| and, nand | a,b,... / out | Known zero dominates AND; NAND negates; 2–26 inputs. |
| or, nor | a,b,... / out | Known one dominates OR; NOR negates; 2–26 inputs. |
| xor, xnor | a,b,... / out | Parity of known bits; unknown otherwise; XNOR negates. |
| mux | a,b,sel / out | 0 selects a, 1 selects b; uncertain selection merges equal bits. |
| tri | a,sel / out | Disabled Z; enabled a; uncertain merges with Z. |
| split | a / out | Inclusive hi/lo, LSB index 0. |
| join | a,b,... / out | Declared parts, ascending pin names are MSB-first. |
| resize | a / out | Explicit zero/sign extension or truncate; out_width and mode. |
| decoder | a / out,valid | bits=1..8; one-hot output; unknown input yields X. |
| encoder | a / out,valid | Exactly one known set bit valid; known zero/multiple invalid with diagnostic; unknown input X. |
| compare | a,b / eq,lt,gt | Unsigned relation, unknown operand yields X. |
| zero_detect | a / out | Any definite one→0, all zero→1, otherwise X. |
| half_adder | a,b / out,carry,overflow,zero,sign | Width 1; modular addition without carry-in. |
| full_adder | a,b,cin / same flags | Width 1; addition including carry-in. |
| add, sub | a,b,cin / same flags | Modulo 2^width; add carry, sub borrow; signed overflow checks full signed range. |
| increment | a / out | Modular a+1; uncertain input all X. |
| shl, shr | a,b / out | Logical shifts; known shift≥width→0; unknown operand all X. |
| alu | a,b,op / out,carry,overflow,zero,sign | Opcodes 0 ADD,1 SUB,2 AND,3 OR,4 XOR,5 SHL,6 SHR; 7/unknown invalid diagnostic. |
| dff, register | d,en,reset,clk / out | Active high enable/reset, declared initial/reset_value, async/sync reset and rising/falling edge; stored Z→X. |
| counter | en,reset,clk / out | Same clock/reset contracts; enabled increment modulo width. |
| latch | d,en,reset / out | Level-sensitive enable, bitwise uncertainty merge and reset contract. |
| ram | addr,d,we,clk / out | Rising-edge write, async read, known read-after-write output next delta; explicit addr_width/depth/fill/initial; uncertain write/address conservative. |
| rom | addr / out | Immutable bounded cells with declared initial/fill; unknown/invalid reads X plus diagnostic. |

Print atlases preserve complete net/port identifiers in the connection register even when a dense overview cannot show every label at readable scale. Detail tiles cover each component and boundary port at least once; neighboring elements may cross the tile edges. A verified video publication marker binds the MP4 and any SRT by hash. Ordinary I/O failures roll back; multi-file crash atomicity and concurrent independent writers are not guaranteed. Verify the marker after an interruption.

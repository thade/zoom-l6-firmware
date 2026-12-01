/* Stock v1.20 (tools/firmware/stock_target.py): capture_source_reuse.ld at the same
 * offsets into v1.20's DSP source span (0x800aac08, 0x1800 later).
 * Source-reuse layout: the stock scatter loader expands the compressed DSP
 * bytes first, then copies added code and zeroed globals over the consumed
 * span. Used by the installed builds (experiments 16-38, the master-reference
 * release included) and by offline fixtures; the planner proves no overlap
 * with the loader or unread code input. ENTRY is overridden by each build's
 * -e option. */
ENTRY(extra_capture)
PHDRS { code PT_LOAD FLAGS(5); globals PT_LOAD FLAGS(6); }
MEMORY {
 added_code (rx) : ORIGIN = 0x800aae88, LENGTH = 0x7378
 added_globals (rw) : ORIGIN = 0x800b2200, LENGTH = 0x780
}
SECTIONS {
 PROVIDE(health_parser_resume = 0x800305cc);
 . = 0x800aae88;
 placement_code_start = .;
 .text : { *(.text*) *(.rodata*) } >added_code :code
 .ARM.exidx : { *(.ARM.exidx*) } >added_code :code
 placement_code_end = .;
 . = 0x800b2200;
 placement_globals_start = .;
 .data : AT(placement_code_end) { *(.data*) } >added_globals :globals
 placement_data_load = LOADADDR(.data);
 .bss (NOLOAD) : { *(.bss*) *(COMMON) } >added_globals :globals
 placement_globals_end = .;
 placement_load_end = placement_code_end + SIZEOF(.data);
 ASSERT(SIZEOF(.data) == 0, "source reuse supports only zero-initialized globals")
 /* MEMORY regions enforce the code/global boundary on final section sizes. */
 ASSERT(placement_globals_end <= 0x800b2980, "reused globals exceed reserved interval")
}

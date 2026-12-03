"""Explicit one-boot reuse proposal inside the original loaded DSP source.

DSP must finish expanding before code replaces its compressed bytes. These
constants are only selected by the explicit source-reuse experiment and its
isolated marker diagnostic.
"""
from stock_target import TARGET
# v1.10: 0x800a9688, 0x800b0a00, 0x800b1180; v1.20 at the same offsets into its span.
CODE_START=TARGET['code_start'] # Leave 640 bytes for the live loader at the span start.
GLOBALS_START=TARGET['globals_start']
GLOBALS_LIMIT=TARGET['globals_limit']
CODE_INTERVAL=(CODE_START,GLOBALS_START)

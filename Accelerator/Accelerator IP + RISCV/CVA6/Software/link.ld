OUTPUT_ARCH(riscv)
ENTRY(_start)
MEMORY { ram (rwx) : ORIGIN = 0x80000000, LENGTH = 2M }
SECTIONS {
 . = ORIGIN(ram);
 .text : { *(.text.start) *(.text*) } > ram
 .rodata : { *(.rodata*) } > ram
 .data : { *(.data*) *(.sdata*) } > ram
 .bss (NOLOAD) : { *(.bss*) *(.sbss*) *(COMMON) } > ram
 _stack_top = ORIGIN(ram) + LENGTH(ram) - 16;
}

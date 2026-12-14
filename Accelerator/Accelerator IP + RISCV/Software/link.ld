ENTRY(_start)
SECTIONS {
 . = 0;
 .text : { *(.text.start) *(.text*) }
 .rodata : { *(.rodata*) *(.srodata*) }
 .data : { *(.data*) *(.sdata*) }
 .bss : { *(.bss*) *(.sbss*) *(COMMON) }
 _end = .;
 _stack_top = 0x4000;
 ASSERT(_end < 0x3c00, "Firmware exceeds RAM: reserve 1KiB stack")
}

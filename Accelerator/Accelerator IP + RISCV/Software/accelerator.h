#ifndef ACCELERATOR_H
#define ACCELERATOR_H
#include <stdint.h>
#define ACCEL_BASE 0x40000000u
#define REG(off) (*(volatile uint32_t *)(ACCEL_BASE+(off)))
#define CONTROL 0x000
#define STATUS 0x004
#define INFO 0x008
#define TASK_TAG 0x00c
#define COMPLETION_TAG 0x010
#define CYCLES 0x014
#define COMPLETED_COUNT 0x018
#define ERROR_CODE 0x01c
#define IRQ_ENABLE 0x020
#define A_BASE 0x100
#define B_BASE 0x200
#define C_BASE 0x300
#define OVERFLOW_BASE 0x400
#define START 1u
#define ACK 2u
#define ABORT 4u
// Polling API: configure/load only while idle; acknowledge before reusing C.
static inline int accel_wait(unsigned timeout) {
 while(timeout--) { uint32_t s=REG(STATUS);if(s&4)return -1;if(s&2)return 0; }
 REG(CONTROL)=ABORT;return -2;
}
#endif

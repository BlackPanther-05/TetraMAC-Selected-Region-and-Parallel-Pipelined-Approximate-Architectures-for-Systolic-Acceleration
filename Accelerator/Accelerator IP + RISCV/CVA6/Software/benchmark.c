#include <stdint.h>
#include "accelerator.h"
#ifdef CPU_ONLY
#include "cpu_vectors.h"
extern uint32_t exact_dot(const volatile uint32_t *,const volatile uint32_t *,int,int,int);
#else
#include "vectors.h"
#ifndef N
#error N required
#endif
#endif
static volatile uint32_t results[TEST_COUNT][ELEMENTS];
static inline uint64_t cycles(void){uint64_t x;asm volatile("rdcycle %0":"=r"(x)::"memory");return x;}
static inline uint64_t instructions(void){uint64_t x;asm volatile("rdinstret %0":"=r"(x)::"memory");return x;}
static void report(uint32_t code){*(volatile uint32_t*)0x20000000=code;for(;;){}}
int main(void){
 uint64_t total_cycles=0,total_instructions=0;
 for(int test=0;test<TEST_COUNT;test++){
  uint64_t ic=instructions(),t=cycles();
#ifdef CPU_ONLY
  for(int row=0;row<N;row++)for(int col=0;col<N;col++)
   results[test][row*N+col]=exact_dot(inputs_a[test]+row*N,inputs_b[test]+col,N,N,MODE);
#else
  REG(CONTROL)=ACK;
  for(int i=0;i<ELEMENTS;i++){REG(A_BASE+4*i)=vectors[test][i];REG(B_BASE+4*i)=vectors[test][ELEMENTS+i];}
  REG(TASK_TAG)=test+1;REG(CONTROL)=START;
  if(accel_wait(1000))report(0x100+test);
  for(int i=0;i<ELEMENTS;i++)results[test][i]=REG(C_BASE+4*i);
  REG(CONTROL)=ACK;
#endif
  total_cycles+=cycles()-t;total_instructions+=instructions()-ic;
  // Exclude validation from the timed region, but check every output.
  for(int i=0;i<ELEMENTS;i++){
#ifdef CPU_ONLY
   if(results[test][i]!=expected[test][i])report(0x300+test);
#else
   if(results[test][i]!=vectors[test][2*ELEMENTS+i])report(0x300+test);
   if(REG(OVERFLOW_BASE+4*i)!=vectors[test][3*ELEMENTS+i])report(0x400+test);
#endif
  }
#ifndef CPU_ONLY
  if(REG(COMPLETION_TAG)!=test+1 || REG(COMPLETED_COUNT)!=test+1)report(0x200+test);
#endif
 }
 *(volatile uint64_t*)0x20000008=total_cycles;
 *(volatile uint64_t*)0x20000010=total_instructions;
 asm volatile("fence iorw,iorw":::"memory");
 report(1);return 0;
}

// Identical 8x8 mathematical workload on every physical array size.
// Smaller arrays tile M/N/K and merge partial dot products in software.
#include <stdint.h>
#include "accelerator.h"
#include "common_vectors.h"
extern uint32_t exact_dot(const volatile uint32_t *,const volatile uint32_t *,int,int,int);
static volatile uint32_t results[TEST_COUNT][WORK_N*WORK_N];
#ifndef CPU_ONLY
static uint8_t nan_flags[WORK_N*WORK_N];
#endif
static inline uint64_t cycles(void){uint64_t x;asm volatile("rdcycle %0":"=r"(x)::"memory");return x;}
static inline uint64_t instructions(void){uint64_t x;asm volatile("rdinstret %0":"=r"(x)::"memory");return x;}
static void report(uint32_t c){*(volatile uint32_t*)0x20000000=c;for(;;){}}
#ifndef CPU_ONLY
// FP8 products and sums with <=8 terms are exact multiples of 2^-9.
// Decode partial FP32 sums to those units, preserving NaNs and avoiding FPU bias.
static int32_t partial_units(uint32_t b){
 uint32_t e=(b>>23)&255,m=b&0x7fffff;
 if(!e)return 0;
 m|=0x800000;
 int shift=(int)e-141;
 uint32_t v=shift>=0?m<<shift:m>>(-shift);
 return b>>31?-(int32_t)v:(int32_t)v;
}
static uint32_t pack_units(int32_t v){
 if(!v)return 0;
 uint32_t m=v<0?(uint32_t)-v:(uint32_t)v;int bit=0;
 for(uint32_t x=m;x>>=1;)bit++;
 uint32_t normal=m<<(31-bit);
 return (v<0?0x80000000u:0)|((uint32_t)(bit+118)<<23)|((normal>>8)&0x7fffff);
}
#endif
int main(void){
 uint64_t total=0,retired=0;
#ifndef CPU_ONLY
 uint32_t jobs=0;
#endif
 for(int t=0;t<TEST_COUNT;t++){
  uint64_t ic=instructions(),start=cycles();
#ifdef CPU_ONLY
  for(int r=0;r<WORK_N;r++)for(int c=0;c<WORK_N;c++)
   results[t][r*WORK_N+c]=exact_dot(inputs_a[t]+r*WORK_N,inputs_b[t]+c,WORK_N,WORK_N,BENCH_MODE);
#else
  for(int i=0;i<WORK_N*WORK_N;i++){results[t][i]=0;nan_flags[i]=0;}
  for(int rb=0;rb<WORK_N;rb+=ARRAY_N)for(int cb=0;cb<WORK_N;cb+=ARRAY_N)
   for(int kb=0;kb<WORK_N;kb+=ARRAY_N){
    for(int r=0;r<ARRAY_N;r++)for(int c=0;c<ARRAY_N;c++){
     REG(A_BASE+4*(r*ARRAY_N+c))=inputs_a[t][(rb+r)*WORK_N+kb+c];
     REG(B_BASE+4*(r*ARRAY_N+c))=inputs_b[t][(kb+r)*WORK_N+cb+c];
    }
    REG(TASK_TAG)=++jobs;REG(CONTROL)=START;
    if(accel_wait(1000))report(0x100+t);
    for(int r=0;r<ARRAY_N;r++)for(int c=0;c<ARRAY_N;c++){
     uint32_t v=REG(C_BASE+4*(r*ARRAY_N+c));int dst=(rb+r)*WORK_N+cb+c;
#if BENCH_MODE==3
     if((v&0x7f800000u)==0x7f800000u)nan_flags[dst]=1;
     else results[t][dst]+=(uint32_t)partial_units(v);
#else
     results[t][dst]+=v;
#endif
    }
    REG(CONTROL)=ACK;
   }
#if BENCH_MODE==3
  for(int i=0;i<WORK_N*WORK_N;i++)results[t][i]=nan_flags[i]?0x7fc00000u:pack_units((int32_t)results[t][i]);
#endif
#endif
  total+=cycles()-start;retired+=instructions()-ic;
  for(int i=0;i<WORK_N*WORK_N;i++){
#ifdef CPU_ONLY
   if(results[t][i]!=expected_cpu[t][i])report(0x300+t);
#else
   if(results[t][i]!=expected_accel[t][i])report(0x300+t);
#endif
  }
#ifndef CPU_ONLY
  if(REG(COMPLETED_COUNT)!=jobs || REG(COMPLETION_TAG)!=jobs || REG(STATUS))report(0x200+t);
#endif
 }
 *(volatile uint64_t*)0x20000008=total;
 *(volatile uint64_t*)0x20000010=retired;
 asm volatile("fence iorw,iorw":::"memory");
 report(1);return 0;
}

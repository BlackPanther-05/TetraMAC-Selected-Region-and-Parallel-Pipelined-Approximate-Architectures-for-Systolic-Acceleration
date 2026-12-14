#include "accelerator.h"
#include "vectors.h"
static void report(unsigned code){*(volatile unsigned *)0x20000000u=code;for(;;){}}
int main(void){
 unsigned test,i;
 for(test=0;test<TEST_COUNT;test++){
  REG(CONTROL)=ACK;
  for(i=0;i<ELEMENTS;i++){
   REG(A_BASE+4*i)=vectors[test][i];
   REG(B_BASE+4*i)=vectors[test][ELEMENTS+i];
  }
  REG(TASK_TAG)=test+1;REG(IRQ_ENABLE)=1;REG(CONTROL)=START;
  if(accel_wait(1000))report(0x100+test);
  if(REG(COMPLETION_TAG)!=test+1 || REG(COMPLETED_COUNT)!=test+1)report(0x200+test);
  for(i=0;i<ELEMENTS;i++){
   if(REG(C_BASE+4*i)!=vectors[test][2*ELEMENTS+i])report(0x300+test);
   if(REG(OVERFLOW_BASE+4*i)!=vectors[test][3*ELEMENTS+i])report(0x400+test);
  }
 }
 REG(CONTROL)=ACK;
 if(REG(STATUS))report(0x500);
 report(1);return 0;
}

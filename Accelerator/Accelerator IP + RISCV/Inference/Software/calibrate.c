#include <stdint.h>
#include "cpu_vectors.h"
extern uint32_t exact_dot(const volatile uint32_t *,const volatile uint32_t *,int,int,int);
static volatile uint32_t result[ELEMENTS];
static void report(uint32_t v){*(volatile uint32_t *)0x20000000u=v;for(;;){}}
int main(void){
 for(int test=0;test<TEST_COUNT;test++){
  for(int row=0;row<N;row++)for(int col=0;col<N;col++)
   result[row*N+col]=exact_dot(inputs_a[test]+row*N,inputs_b[test]+col,N,N,MODE);
  for(int i=0;i<ELEMENTS;i++)if(result[i]!=expected[test][i])report(0x100u+test*ELEMENTS+i);
 }
 report(1);return 0;
}

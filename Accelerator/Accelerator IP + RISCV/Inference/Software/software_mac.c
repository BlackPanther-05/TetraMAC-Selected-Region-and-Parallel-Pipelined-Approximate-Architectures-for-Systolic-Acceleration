#include <stdint.h>
uint32_t software_mul(uint32_t a,uint32_t b){uint32_t p=0;while(b){if(b&1)p+=a;a<<=1;b>>=1;}return p;}
int __mulsi3(int a,int b){return (int)software_mul((uint32_t)a,(uint32_t)b);}
static uint32_t rounded_shift(uint32_t x,int n){
 if(n<=0)return x<<(-n);
 if(n>=32)return 0;
 uint32_t q=x>>n,mask=(1u<<n)-1,rem=x&mask,half=1u<<(n-1);
 return q+(rem>half || (rem==half && (q&1)));
}
uint32_t exact_fp8_product(uint32_t a,uint32_t b){
 uint32_t sign=(a^b)&128,aa=a&127,bb=b&127;
 if(aa==127 || bb==127)return 127;
 if(!aa || !bb)return sign;
 int ea=aa>>3,eb=bb>>3;uint32_t ma=aa&7,mb=bb&7;
 if(ea)ma+=8;else ea=1;
 if(eb)mb+=8;else eb=1;
 uint32_t p=software_mul(ma,mb);int bit=0;for(uint32_t t=p;t>>=1;)bit++;
 int e=bit+ea+eb-13;
 if(e<=0){uint32_t f=rounded_shift(p,11-ea-eb);return sign|(f>=8?8:f);}
 uint32_t m=rounded_shift(p,bit-3);
 if(m==16){m=8;e++;}
 if(e>15 || (e==15 && m>14))return sign|126;
 return sign|((uint32_t)e<<3)|(m-8);
}
int32_t fp8_units(uint32_t p){
 int e=(p>>3)&15;int32_t m=p&7;
 if(e)m=(m+8)<<(e-1);
 return (p&128)?-m:m;
}
uint32_t pack_units(int32_t x){
 if(!x)return 0;
 uint32_t m=x<0?(uint32_t)(-x):(uint32_t)x;int bit=0;
 for(uint32_t t=m;t>>=1;)bit++;
 uint32_t normal=m<<(31-bit);
 return (x<0?0x80000000u:0)|((uint32_t)(bit+118)<<23)|((normal>>8)&0x7fffff);
}
uint32_t exact_dot(const volatile uint32_t *a,const volatile uint32_t *b,int n,int stride,int mode){
 #ifdef BENCH_MODE
 mode=BENCH_MODE;
 #endif
 int32_t sum=0;int nan=0;
 for(int k=0;k<n;k++){
  uint32_t x=a[k]&255,y=b[k*stride]&255;
  if(mode==3){uint32_t p=exact_fp8_product(x,y);nan|=(p&127)==127;sum+=fp8_units(p);}
  else if(mode==0)sum+=(int32_t)software_mul(x,y);
  else {int32_t sx=(int8_t)x,sy=(int8_t)y;int32_t p=(int32_t)software_mul(sx<0?-sx:sx,sy<0?-sy:sy);if((sx<0)!=(sy<0))p=-p;sum+=mode==2?(p>>4):p;}
 }
 return mode==3?(nan?0x7fc00000u:pack_units(sum)):(uint32_t)sum;
}

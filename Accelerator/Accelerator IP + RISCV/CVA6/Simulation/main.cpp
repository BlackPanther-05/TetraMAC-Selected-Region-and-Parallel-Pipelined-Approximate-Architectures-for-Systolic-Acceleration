#include "Vcva6_accelerator_sim.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <vector>
static std::vector<uint8_t> ram(2*1024*1024);
static uint64_t transactions=0, measured_cycles=0, measured_instructions=0;
static uint64_t sim_cycle=0, launches=0, completions=0, native_busy=0;
static uint64_t reads=0, writes=0, polls=0, busy_polls=0, last_launch=0;
extern "C" void audit_event(int kind,int mode,int value) {
 switch(kind) {
 case 0: ++launches;last_launch=sim_cycle;break;
 case 1: ++completions;
  std::printf("NATIVE mode=%d launch=%llu done=%llu elapsed=%llu busy_cycles=%d\n",mode,
   (unsigned long long)last_launch,(unsigned long long)sim_cycle,
   (unsigned long long)(sim_cycle-last_launch),value);break;
 case 2: ++native_busy;break;
 case 3: ++reads;break;
 case 4: ++writes;break;
 case 5: ++polls;if(value&1)++busy_polls;break;
 default: std::abort();
 }
}
static size_t offset(uint64_t a) {
 if(a<0x80000000ULL || a-0x80000000ULL+8>ram.size()) {
  std::fprintf(stderr,"Invalid RAM address 0x%llx\n",(unsigned long long)a);std::exit(2);
 }
 return a-0x80000000ULL;
}
extern "C" uint64_t ram_read(uint64_t a) {
 ++transactions;size_t o=offset(a);uint64_t v=0;
 for(int i=0;i<8;i++)v|=uint64_t(ram[o+i])<<(8*i);return v;
}
extern "C" void ram_write(uint64_t a,uint64_t v,uint8_t s) {
 if(a==0x20000008ULL){measured_cycles=v;return;}
 if(a==0x20000010ULL){measured_instructions=v;return;}
 ++transactions;size_t o=offset(a);for(int i=0;i<8;i++)if(s&(1<<i))ram[o+i]=v>>(8*i);
}
int main(int argc,char**argv) {
 if(argc<3){std::fprintf(stderr,"usage: simulator firmware.bin mode [maxcycles]\n");return 2;}
 auto ctx=std::make_unique<VerilatedContext>();ctx->commandArgs(argc,argv);
 auto top=std::make_unique<Vcva6_accelerator_sim>(ctx.get());
 std::ifstream f(argv[1],std::ios::binary);if(!f)return 2;
 f.read(reinterpret_cast<char*>(ram.data()),ram.size());
 top->mode_i=std::atoi(argv[2]);top->rst_ni=0;
 uint64_t max=argc>3?std::strtoull(argv[3],nullptr,10):10000000;
 for(uint64_t cycle=0;cycle<max+20;cycle++) {
  sim_cycle=cycle>=20?cycle-20:0;
  top->rst_ni=cycle>=20;
  top->clk_i=0;top->eval();ctx->timeInc(500);
  top->clk_i=1;top->eval();ctx->timeInc(500);
  if(top->exit_o) {
   std::printf("%s CVA6 firmware: code=%u cycles=%llu axi_ram_beats=%llu\n",
    top->exit_o==1?"PASS":"FAIL",top->exit_o,
    (unsigned long long)(cycle-19),(unsigned long long)transactions);
   std::printf("MEASURED cycles=%llu instructions=%llu\n",(unsigned long long)measured_cycles,(unsigned long long)measured_instructions);
   std::printf("AUDIT launches=%llu completions=%llu native_busy_cycles=%llu mmio_reads=%llu mmio_writes=%llu status_polls=%llu busy_polls=%llu\n",
    (unsigned long long)launches,(unsigned long long)completions,(unsigned long long)native_busy,
    (unsigned long long)reads,(unsigned long long)writes,(unsigned long long)polls,(unsigned long long)busy_polls);
   top->final();return top->exit_o==1?0:1;
  }
  if(ctx->gotFinish())return 3;
 }
 std::fprintf(stderr,"CVA6 TIMEOUT after %llu cycles, RAM transactions=%llu\n",(unsigned long long)max,(unsigned long long)transactions);return 4;
}

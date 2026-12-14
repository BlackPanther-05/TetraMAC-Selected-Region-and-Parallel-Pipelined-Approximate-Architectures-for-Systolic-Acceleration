module old(input [26:0] value,input [4:0] amount,output [26:0] r); localparam PW=27,SHIFTW=5;
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer j;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   lost=0;
   for(j=0;j<PW;j=j+1) if(j<amount) lost=lost|value[j];
   shifted=amount>=PW ? 0 : value>>amount;
   jam=shifted;
   jam[0]=shifted[0]|lost;
  end
 endfunction
assign r=jam(value,amount); endmodule
module new(input [26:0] value,input [4:0] amount,output [26:0] r); localparam PW=27,SHIFTW=5;
 // Constant-distance shift-and-jam stages avoid one amount comparator
 // per product bit. Saturating distances preserve sticky for any width.
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer stage;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   shifted=value;lost=0;
   for(stage=0;stage<SHIFTW;stage=stage+1) begin
    if(amount[stage]) begin
     if((1<<stage)>=PW) shifted={{(PW-1){1'b0}},(|shifted)};
     else begin
      lost=|(shifted << (PW-(1<<stage)));
      shifted=shifted >> (1<<stage);
      shifted[0]=shifted[0]|lost;
     end
    end
   end
   jam=shifted;
  end
 endfunction
assign r=jam(value,amount); endmodule
module proof(input [26:0] value,input [4:0] amount,output mismatch);wire [26:0] x,y;old a(value,amount,x);new b(value,amount,y);assign mismatch=|(x^y);endmodule

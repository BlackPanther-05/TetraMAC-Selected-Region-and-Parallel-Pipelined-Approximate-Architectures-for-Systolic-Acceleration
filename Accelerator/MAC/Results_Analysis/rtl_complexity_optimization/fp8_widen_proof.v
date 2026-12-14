module old(input [7:0] a,output reg [31:0] r);
 reg [3:0] m;reg [7:0] e;integer j;
 always @* begin
  m={1'b0,a[2:0]};e=8'd121;r=0;
  if(a[6:3]==0) begin
   for(j=0;j<3;j=j+1) if(!m[3] && m!=0) begin m=m<<1;e=e-1'b1;end
   r=(m==0)?{a[7],31'b0}:{a[7],e,m[2:0],20'b0};
  end else if(a[6:0]==7'h7f) r=32'h7fc00000;
  else begin e={4'b0,a[6:3]}+8'd120;r={a[7],e,a[2:0],20'b0};end
 end
endmodule

module new(input [7:0] a,output reg [31:0] r);
 reg [3:0] m;reg [7:0] e;integer j;
 always @* begin
  // The loop index is procedural bookkeeping, never architectural state.
  j=0;m={1'b0,a[2:0]};e=8'd121;r=0;
  if(a[6:3]==0) begin
   for(j=0;j<3;j=j+1) if(!m[3] && m!=0) begin m=m<<1;e=e-1'b1;end
   r=(m==0)?{a[7],31'b0}:{a[7],e,m[2:0],20'b0};
  end else if(a[6:0]==7'h7f) r=32'h7fc00000;
  else begin e={4'b0,a[6:3]}+8'd120;r={a[7],e,a[2:0],20'b0};end
 end
endmodule

module proof(input [7:0] a,output mismatch);wire [31:0] x,y;old o(a,x);new n(a,y);assign mismatch=|(x^y);endmodule

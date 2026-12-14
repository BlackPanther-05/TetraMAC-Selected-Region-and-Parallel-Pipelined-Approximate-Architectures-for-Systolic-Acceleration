// Binary32 add with RNE, gradual underflow, canonical NaN. No exception flags.
// Three rounding bits and sticky alignment; bounded balanced leading-zero logic.
// This is a non-fused addition of already rounded multiplier results.
module mac_fp32_add(input [31:0] a,b, output reg [31:0] r);
 // Logarithmic right-shift-with-jam. Each stage folds only the bits it
 // discards into sticky; a sticky bit remains sticky through later stages.
 // Upper shift bits saturate all shifts >=32 to a single nonzero sticky bit.
 function [26:0] jam;
  input [26:0] v; input [7:0] n;
  reg [26:0] t;
  begin
   t=v;
   if(n[0]) t={1'b0,t[26:2],(|t[1:0])};
   if(n[1]) t={2'b0,t[26:3],(|t[2:0])};
   if(n[2]) t={4'b0,t[26:5],(|t[4:0])};
   if(n[3]) t={8'b0,t[26:9],(|t[8:0])};
   if(n[4]) t={16'b0,t[26:17],(|t[16:0])};
   if(|n[7:5]) t={26'b0,(|v)};
   jam=t;
  end
 endfunction
 function [4:0] lz27;
  input [26:0] v; reg [31:0] t; reg [5:0] n;
  begin
   t={v,5'b0}; n=0;
   if(t[31:16]==0) begin n=n+16;t=t<<16;end
   if(t[31:24]==0) begin n=n+8;t=t<<8;end
   if(t[31:28]==0) begin n=n+4;t=t<<4;end
   if(t[31:30]==0) begin n=n+2;t=t<<2;end
   if(t[31]==0) n=n+1;
   lz27=n[4:0];
  end
 endfunction
 reg [7:0] ea,eb,el,es,delta;
 reg [23:0] ma,mb,ml,ms;
 reg sl,ss;
 reg [26:0] big,aligned_small,norm;
 reg [27:0] total;
 reg subtract;
 reg [27:0] addend;
 reg [27:0] add_big, subtract_word, csa_sum, csa_carry;
 reg [24:0] rounded;
 reg signed [10:0] exponent;
 reg [4:0] zeros;
 reg [7:0] left;
 always @* begin
  ea=(a[30:23]==0)?8'd1:a[30:23];
  eb=(b[30:23]==0)?8'd1:b[30:23];
  ma={a[30:23]!=0,a[22:0]};mb={b[30:23]!=0,b[22:0]};
  // Unsigned binary32 magnitude encoding is monotonic, including subnormals.
  // Special values are handled by the existing final override below.
  if(a[30:0]>=b[30:0]) begin
   el=ea;es=eb;ml=ma;ms=mb;sl=a[31];ss=b[31];
  end else begin
   el=eb;es=ea;ml=mb;ms=ma;sl=b[31];ss=a[31];
  end
  delta=el-es;big={ml,3'b0};aligned_small=jam({ms,3'b0},delta);
  // Share one add/sub datapath instead of separate sum and difference cones.
  subtract=sl^ss;
  addend={1'b0,aligned_small}^{28{subtract}};
  // Compress the subtraction carry-in before the single final carry chain.
  add_big={1'b0,big};
  subtract_word={27'b0,subtract};
  csa_sum=add_big^addend^subtract_word;
  csa_carry=((add_big&addend)|(add_big&subtract_word)|
             (addend&subtract_word))<<1;
  total=csa_sum+csa_carry;
  exponent=$signed({3'b0,el});norm=total[26:0];zeros=0;left=0;rounded=0;r=0;
  if(total[27]) begin
   norm=total[27:1];norm[0]=norm[0]|total[0];exponent=exponent+1;
  end else if(norm!=0) begin
   zeros=lz27(norm);
   left=(exponent>zeros)?{3'b0,zeros}:(el-1'b1);
   norm=norm<<left;exponent=exponent-$signed({3'b0,left});
  end
  rounded={1'b0,norm[26:3]}+(norm[2] && (norm[1] || norm[0] || norm[3]));
  if(rounded[24]) begin rounded=rounded>>1;exponent=exponent+1;end
  if(total==0) r={(a[31]&b[31]),31'b0};
  else if(exponent>=255) r={sl,8'hff,23'b0};
  else r={sl,((exponent==1 && !rounded[23])?8'b0:exponent[7:0]),rounded[22:0]};
  if(a[30:23]==255 || b[30:23]==255) begin
   if((a[30:23]==255 && |a[22:0]) || (b[30:23]==255 && |b[22:0]) ||
      (a[30:23]==255 && b[30:23]==255 && a[31]!=b[31])) r=32'h7fc00000;
   else if(a[30:23]==255) r={a[31],8'hff,23'b0};
   else r={b[31],8'hff,23'b0};
  end
 end
endmodule

// E4M3FN -> binary32 is exact, including signed zero and canonical NaN.
module mac_fp8_to_fp32(input [7:0] a,output reg [31:0] r);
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

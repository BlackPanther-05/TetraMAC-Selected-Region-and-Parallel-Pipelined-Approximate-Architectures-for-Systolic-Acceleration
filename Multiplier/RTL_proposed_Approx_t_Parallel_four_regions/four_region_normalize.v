// Balanced leading-zero detection and normalization in one shared mux tree.
module four_region_normalize #(parameter WIDTH=24)(
 input [WIDTH-1:0] value,
 output [WIDTH-1:0] normalized,
 output [$clog2(WIDTH)-1:0] shift
);
 localparam STAGES=$clog2(WIDTH);
 localparam PAD_WIDTH=1<<STAGES;
 wire [PAD_WIDTH-1:0] data[0:STAGES];
 generate if(PAD_WIDTH==WIDTH) begin : no_padding
  assign data[0]=value;
 end else begin : padding
  assign data[0]={value,{(PAD_WIDTH-WIDTH){1'b0}}};
 end endgenerate
 genvar i;
 generate for(i=0;i<STAGES;i=i+1) begin : stage
  localparam STEP=1<<(STAGES-1-i);
  wire empty=!(|data[i][PAD_WIDTH-1:PAD_WIDTH-STEP]);
  assign data[i+1]=empty?data[i]<<STEP:data[i];
  assign shift[STAGES-1-i]=empty;
 end endgenerate
 assign normalized=data[STAGES][PAD_WIDTH-1:PAD_WIDTH-WIDTH];
endmodule

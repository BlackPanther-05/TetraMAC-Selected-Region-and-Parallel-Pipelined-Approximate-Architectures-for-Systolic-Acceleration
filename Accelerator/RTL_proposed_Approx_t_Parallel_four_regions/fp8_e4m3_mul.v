module fp8_e4m3_mul(
 input [7:0] A,B, output [7:0] R
);
 four_region_float_mul #(.EB(4),.FB(3),.CW(8),.CF(0),.BIAS(7),.FINITE_ONLY(1))
 core(A,B,R);
endmodule

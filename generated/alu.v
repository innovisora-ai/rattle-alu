module alu(
  input wire [7:0] a,
  input wire [7:0] b,
  input wire [7:0] op,
  output wire [7:0] result
);
  wire or_reduce_349;
  wire [2:0] v37;
  wire [7:0] v41;
  wire v35;
  wire [7:0] v43;
  wire [7:0] v38_narrowed;
  wire v31;
  wire [7:0] v44;
  wire [7:0] v32;
  wire v27;
  wire [7:0] v46;
  wire [7:0] v28;
  wire v26;
  wire v23;
  wire [7:0] v48;
  wire [7:0] v24;
  wire v19;
  wire [7:0] v50;
  wire [7:0] v20;
  wire v18;
  wire v11;
  wire [7:0] v52;
  wire [7:0] v14;
  wire v2;
  wire [7:0] v54;
  wire [7:0] v5;
  wire [7:0] v56;
  assign or_reduce_349 = |op[7:3];
  assign v37 = b[2:0];
  assign v41 = a >> v37;
  assign v35 = ~(or_reduce_349 | (&op[2:0]));
  assign v43 = v41 & {8{~or_reduce_349}};
  assign v38_narrowed = a << v37;
  assign v31 = op < 8'h06;
  assign v44 = v35 ? v38_narrowed : v43;
  assign v32 = ~a;
  assign v27 = op < 8'h05;
  assign v46 = v31 ? v32 : v44;
  assign v28 = a ^ b;
  assign v26 = |op[7:2];
  assign v23 = op[7:2] == 6'h00;
  assign v48 = v27 ? v28 : v46;
  assign v24 = a | b;
  assign v19 = ~(v26 | (&op[1:0]));
  assign v50 = v23 ? v24 : v48;
  assign v20 = a & b;
  assign v18 = |op[7:1];
  assign v11 = op[7:1] == 7'h00;
  assign v52 = v19 ? v20 : v50;
  assign v14 = a - b;
  assign v2 = ~(v18 | op[0]);
  assign v54 = v11 ? v14 : v52;
  assign v5 = a + b;
  assign v56 = v2 ? v5 : v54;
  assign result = v56;
endmodule

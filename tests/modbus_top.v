// SPDX-License-Identifier: Apache-2.0
// Expose both the full receiver and the independent, combinational byte update.
module modbus_top(
    input wire [15:0] seed,
    input wire [7:0] data,
    output wire [15:0] result,
    input wire clk, rst, abort_frame, in_valid, in_last, out_ready,
    input wire [7:0] in_data,
    output wire in_ready, out_valid, out_length_ok, out_ok,
    output wire [8:0] out_length,
    output wire [15:0] out_residue
);
    crc16_modbus probe(.seed(seed), .data(data), .result(result));
    modbus_rtu_rx dut(
        .clk(clk), .rst(rst), .abort_frame(abort_frame),
        .in_valid(in_valid), .in_ready(in_ready), .in_data(in_data), .in_last(in_last),
        .out_valid(out_valid), .out_ready(out_ready), .out_length(out_length),
        .out_residue(out_residue), .out_length_ok(out_length_ok), .out_ok(out_ok)
    );
endmodule

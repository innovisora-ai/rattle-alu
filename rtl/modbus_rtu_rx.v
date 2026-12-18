// SPDX-License-Identifier: Apache-2.0
// Byte stream from an external RTU framer, including the two wire CRC bytes.
// A verdict describes length and CRC only. 257 means 257 bytes or more.
module modbus_rtu_rx(
    input wire clk,
    input wire rst,
    input wire abort_frame,
    input wire in_valid,
    output wire in_ready,
    input wire [7:0] in_data,
    input wire in_last,
    output reg out_valid,
    input wire out_ready,
    output reg [8:0] out_length,
    output reg [15:0] out_residue,
    output wire out_length_ok,
    output wire out_ok
);
    reg [15:0] crc;
    reg [8:0] count;
    wire [15:0] next_crc;
    wire [8:0] next_count = count == 9'd257 ? count : count + 9'd1;

    crc16_modbus update_crc(.seed(crc), .data(in_data), .result(next_crc));
    assign in_ready = !rst && !abort_frame && (!out_valid || out_ready);
    assign out_length_ok = out_length >= 9'd4 && out_length <= 9'd256;
    assign out_ok = out_length_ok && out_residue == 16'h0000;

    always @(posedge clk) begin
        if (rst) begin
            crc <= 16'hffff;
            count <= 0;
            out_valid <= 0;
            out_length <= 0;
            out_residue <= 0;
        end else begin
            if (out_valid && out_ready)
                out_valid <= 0;
            if (abort_frame) begin
                // Discard only the partial frame. Preserve a stalled verdict.
                crc <= 16'hffff;
                count <= 0;
            end else if (in_valid && in_ready) begin
                if (in_last) begin
                    out_valid <= 1;
                    out_length <= next_count;
                    out_residue <= next_crc;
                    crc <= 16'hffff;
                    count <= 0;
                end else begin
                    crc <= next_crc;
                    count <= next_count;
                end
            end
        end
    end
endmodule

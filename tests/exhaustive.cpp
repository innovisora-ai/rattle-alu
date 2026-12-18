// SPDX-License-Identifier: Apache-2.0
// Independent reference. No compiler data or generated expressions are reused.
#include "Valu.h"
#include "verilated.h"

#include <cstdint>
#include <cstdio>

static std::uint8_t reference(unsigned a, unsigned b, unsigned op) {
    switch (op) {
        case 0: return std::uint8_t(a + b);
        case 1: return std::uint8_t(a - b);
        case 2: return a & b;
        case 3: return a | b;
        case 4: return a ^ b;
        case 5: return std::uint8_t(~a);
        case 6: return std::uint8_t(a << (b % 8));
        case 7: return a >> (b % 8);
        default: return 0;
    }
}

int main(int argc, char** argv) {
    VerilatedContext context;
    context.commandArgs(argc, argv);
    Valu dut{&context};
    constexpr const char* names[] = {"ADD", "SUB", "AND", "OR", "XOR", "NOT", "SHL", "SHR"};
    unsigned checked = 0;
    for (unsigned op = 0; op < 256; ++op) {
        dut.op = op;
        for (unsigned a = 0; a < 256; ++a) {
            dut.a = a;
            for (unsigned b = 0; b < 256; ++b) {
                dut.b = b;
                dut.eval();
                const unsigned expected = reference(a, b, op);
                const unsigned actual = dut.result;
                if (actual != expected) {
                    std::fprintf(stderr, "FAIL op=0x%02x a=0x%02x b=0x%02x "
                                 "expected=0x%02x got=0x%02x\n", op, a, b, expected, actual);
                    dut.final();
                    return 1;
                }
                ++checked;
            }
        }
        if (op < 8) std::printf("PASS %u %-3s       65536 vectors\n", op, names[op]);
    }
    dut.final();
    std::printf("PASS 8..255   %u reserved vectors (zero output)\n", checked - 8 * 65536);
    std::printf("PASS %u / 16777216 input combinations, 0 mismatches\n", checked);
    return checked == (1u << 24) ? 0 : 1;
}

// SPDX-License-Identifier: Apache-2.0
#include "Vmodbus_top.h"
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <random>
#include <vector>

using Bytes = std::vector<uint8_t>;
static void check(bool condition, const char *message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << "\n";
        std::exit(1);
    }
}

// Independent MSB-first register with generator 0x8005. Feed each byte LSB first.
static uint16_t reverse16(uint16_t x) {
    uint16_t r = 0;
    for (int i = 0; i < 16; ++i, x >>= 1) r = (r << 1) | (x & 1);
    return r;
}
static uint16_t update(uint16_t seed, uint8_t byte) {
    uint16_t reg = reverse16(seed);
    for (int i = 0; i < 8; ++i, byte >>= 1) {
        bool feedback = ((reg >> 15) ^ byte) & 1;
        reg <<= 1;
        if (feedback) reg ^= 0x8005;
    }
    return reverse16(reg);
}
static uint16_t crc(const Bytes &frame) {
    uint16_t r = 0xffff;
    for (auto b : frame) r = update(r, b);
    return r;
}
static Bytes append_crc(Bytes payload) {
    uint16_t r = crc(payload);
    payload.push_back(r & 0xff);
    payload.push_back(r >> 8);
    return payload;
}

struct Test {
    Vmodbus_top dut;
    std::mt19937 rng{12345};
    unsigned checked = 0;
    void tick() {
        dut.clk = 0; dut.eval();
        dut.clk = 1; dut.eval();
        dut.clk = 0; dut.eval();
    }
    void reset() {
        dut.rst = 1;
        dut.in_valid = dut.abort_frame = dut.out_ready = 0;
        tick();
        check(!dut.out_valid && !dut.in_ready, "reset");
        dut.rst = 0; dut.eval();
    }
    void verdict(const Bytes &frame) {
        bool length_ok = frame.size() >= 4 && frame.size() <= 256;
        uint16_t residue = crc(frame);
        check(dut.out_valid, "missing verdict");
        check(dut.out_length == std::min<size_t>(frame.size(), 257), "length");
        check(dut.out_length_ok == length_ok, "length flag");
        check(dut.out_residue == residue, "residue");
        check(dut.out_ok == (length_ok && residue == 0), "combined verdict");
    }
    void frame(const Bytes &bytes, bool gaps = false) {
        dut.out_ready = 1;
        for (size_t i = 0; i < bytes.size(); ++i) {
            dut.in_last = i + 1 == bytes.size();
            dut.in_data = bytes[i];
            if (gaps && rng() % 4 == 0) {
                dut.in_valid = 0;
                tick();
                check(!dut.out_valid, "verdict during idle");
            }
            dut.in_valid = 1; dut.eval();
            check(dut.in_ready, "unexpected input stall");
            tick();
            check(dut.out_valid == dut.in_last, "verdict timing");
        }
        verdict(bytes);
        ++checked;
    }
};

int main(int argc, char **argv) {
    Verilated::commandArgs(argc, argv);
    Test t;
    auto &dut = t.dut;
    t.reset();
    for (unsigned seed = 0; seed < 65536; ++seed) {
        dut.seed = seed;
        for (unsigned byte = 0; byte < 256; ++byte) {
            dut.data = byte;
            dut.eval();
            if (dut.result != update(seed, byte)) {
                std::cerr << "FAIL: seed=" << seed << " byte=" << byte << "\n";
                return 1;
            }
        }
    }
    std::cout << "PASS: 16777216 CRC state and byte combinations\n";
    const Bytes request{1, 3, 0, 0, 0, 10, 0xc5, 0xcd};
    check(crc({'1','2','3','4','5','6','7','8','9'}) == 0x4b37, "catalogue check");
    check(crc(request) == 0, "fixed Modbus request");
    t.frame(request);
    // Hold the next byte stable while the previous result is backpressured.
    dut.out_ready = 0; dut.in_data = 0x73; dut.in_last = 1;
    for (int i = 0; i < 10; ++i) {
        t.tick();
        check(!dut.in_ready, "backpressure");
        t.verdict(request);
    }
    dut.abort_frame = 1;
    t.tick();
    t.verdict(request);
    dut.abort_frame = 0;
    t.frame({0x73});  // consume the result and complete a new frame on one edge
    t.frame({0xff, 0xff}); // residue zero, too short
    t.frame({0});
    dut.in_data = 0xff; dut.in_last = 0; t.tick();
    dut.abort_frame = 1; t.tick();
    check(!dut.in_ready && !dut.out_valid, "abort");
    dut.abort_frame = 0; t.frame(request);
    t.reset(); // reset also discards a pending result
    dut.in_valid = 1; dut.in_last = 0; t.tick();
    t.reset(); // reset during an unfinished frame
    t.frame(request);
    for (unsigned bit = 0; bit < request.size() * 8; ++bit) {
        Bytes damaged = request;
        damaged[bit / 8] ^= 1u << (bit % 8);
        t.frame(damaged);
        check(!dut.out_ok, "undetected single-bit error");
    }
    Bytes swapped = request;
    std::swap(swapped[6], swapped[7]);
    t.frame(swapped);
    check(!dut.out_ok, "reversed CRC");
    t.frame(Bytes(request.begin(), request.end() - 1));
    check(!dut.out_ok, "truncated request");
    for (unsigned n : {3, 4, 255, 256, 257, 516, 1029}) {
        t.frame(append_crc(Bytes(n - 2, 0x55)), true);
        check(dut.out_ok == (n >= 4 && n <= 256), "size boundary");
    }
    for (int i = 0; i < 1000; ++i) {
        Bytes payload(2 + t.rng() % 253);
        for (auto &b : payload) b = t.rng() & 255;
        auto packet = append_crc(payload);
        if (i % 2) packet[t.rng() % packet.size()] ^= 1;
        t.frame(packet, true);
        check(dut.out_ok == (i % 2 == 0), "random frame");
    }
    dut.in_valid = 0; t.tick();
    check(!dut.out_valid, "duplicated verdict");
    dut.final();
    std::cout << "PASS: " << t.checked << " frames, stalls, abort and reset\n";
}

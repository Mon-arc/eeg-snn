// Spike bandpass filter, 300-3000 Hz at 30 kHz: two biquads in a row (a "cascade").
//
//   x ──► [ biquad, section 0 ] ──► [ biquad, section 1 ] ──► y
//          low-pass half              high-pass half
//          (removes > 3 kHz hiss)     (removes < 300 Hz hum/drift)
//
// This module contains no arithmetic of its own. It is STRUCTURAL: it creates two copies
// ("instances") of rtl/biquad.v, gives each its own coefficients, and wires them together.
//
// Handshake: the same in_valid / out_valid scheme as biquad. Each biquad registers its
// output, so a sample takes 2 clock cycles to get through (latency = 2).
//
// Coefficients: S0_* are section 0, S1_* are section 1 (Q2.14). The defaults are the
// design values; the test overrides them from model/bandpass_fixed.py.
//
// Run `make test-bandpass` from the project root (it tests 16-bit and 24-bit STATE_BITS).

module bandpass #(
    parameter integer        WIDTH      = 16,
    parameter integer        STATE_BITS = 24,
    parameter signed  [15:0] S0_B0      = 925,
                             S0_B1      = 1850,
                             S0_B2      = 925,
    parameter signed  [15:0] S0_A1      = -20403,
                             S0_A2      = 8034,
    parameter signed  [15:0] S1_B0      = 16384,
                             S1_B1      = -32768,
                             S1_B2      = 16384,
    parameter signed  [15:0] S1_A1      = -31361,
                             S1_A2      = 15050
) (
    input  wire                    clk,
    input  wire                    rst,
    input  wire                    in_valid,
    input  wire signed [WIDTH-1:0] x,
    output wire                    out_valid,  // wire, not reg: an instance drives it
    output wire signed [WIDTH-1:0] y
);

  wire s0_output_valid;
  wire signed [WIDTH-1:0] s0_y;

  // Section 0 biquad: low-pass half
  // Removes hiss above 3kHz.
  biquad #(
      .WIDTH(WIDTH),
      .STATE_BITS(STATE_BITS),
      .B0(S0_B0),
      .B1(S0_B1),
      .B2(S0_B2),
      .A1(S0_A1),
      .A2(S0_A2)
  ) s0_biquad (
      .clk(clk),
      .rst(rst),
      .in_valid(in_valid),
      .x(x),
      .out_valid(s0_output_valid),
      .y(s0_y)
  );


  // Section 1 biquad: high-pass half
  // Removes hum  below 300hz.
  biquad #(
      .WIDTH(WIDTH),
      .STATE_BITS(STATE_BITS),
      .B0(S1_B0),
      .B1(S1_B1),
      .B2(S1_B2),
      .A1(S1_A1),
      .A2(S1_A2)
  ) s1_biquad (
      .clk(clk),
      .rst(rst),
      .in_valid(s0_output_valid),
      .x(s0_y),
      .out_valid(out_valid),
      .y(y)
  );

endmodule

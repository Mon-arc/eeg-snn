// One biquad (2nd-order IIR filter section), Direct Form I, fixed point.
// Step 5a: the feedback memory (y1, y2) is WIDTH bits, the same as the input/output.
//
// Every in_valid sample computes:
//
//   acc = B0*x + B1*x1 + B2*x2 - A1*y1 - A2*y2      (exact, never rounded, ACC_W bits)
//   y   = saturate( round(acc / 2^Q) )               (back to WIDTH bits)
//
//   x1, x2 = the previous two inputs      (x[n-1], x[n-2])
//   y1, y2 = the previous two outputs     (y[n-1], y[n-2])
//
// Spec (same handshake as moving_avg2), on each rising clock edge:
//   rst high      -> clear all stored samples, y and out_valid to 0
//   in_valid high -> y <= new output, shift the history (x2<=x1, x1<=x, y2<=y1, y1<=new y),
//                    out_valid <= 1
//   in_valid low  -> out_valid <= 0; y and all history hold
//
// Fixed-point notes:
//   - Coefficients are Q2.14: the integer 16384 means 1.0. The defaults are the low-pass
//     half of the bandpass (section 0). The test overrides them with each section's values,
//     computed by model/bandpass_fixed.py, so never hand-copy numbers here.
//   - A product of two 16-bit numbers needs 32 bits; a sum of 5 of them needs 32 + 3.
//   - round(acc / 2^Q) = (acc + 2^(Q-1)) >>> Q   (round to nearest, ties go up). Signed shift!
//   - Saturate: if the rounded value is above the largest WIDTH-bit number, output the largest;
//     below the smallest, output the smallest; otherwise keep its low WIDTH bits.
//   - The value stored in y1 must be the SATURATED value (it's what the model stores).
//
// Run `make test-biquad` from the project root to check your work (it tests both sections).

module biquad #(
    parameter integer          WIDTH = 16,
    parameter integer          Q     = 14,       // coefficient fraction bits
    parameter signed [15:0]    B0    = 925,
    parameter signed [15:0]    B1    = 1850,
    parameter signed [15:0]    B2    = 925,
    parameter signed [15:0]    A1    = -20403,
    parameter signed [15:0]    A2    = 8034
) (
    input  wire                    clk,
    input  wire                    rst,
    input  wire                    in_valid,
    input  wire signed [WIDTH-1:0] x,
    output reg                     out_valid,
    output reg  signed [WIDTH-1:0] y
);

    localparam integer ACC_W = WIDTH + 16 + 3;   // 16-bit sample * 16-bit coef, + 3 guard bits
    localparam integer SHFT  = ACC_W - Q;   // 35-bits (ACC_W) shifted right >>> 14-bits (Q) = 21-bits (ACC_W-Q)
    localparam signed  [SHFT-1:0]   MAX 	 = (2**(WIDTH-1) - 1);
    localparam signed  [SHFT-1:0]	  MIN		 = -(2**(WIDTH-1));

		// Declare all history retaining bits for filter
		reg signed [WIDTH-1:0] x1, x2, y2;

    // The accumulator: a signed ACC_W-bit wire equal to this  5-term sum:
		// acc = B0*x + B1*x1 + B2*x2 - A1*y1 - A2*y2 (exact, never rounded, ACC_W bits)
		wire signed [ACC_W-1:0] acc = B0*x + B1*x1 + B2*x2 - A1*y - A2*y2; // Decided against keeping y1 (bc y1=y), saved 16 ff in synth

    // The rounded value: (acc + half) >>> Q. needs 21-bits after shifting if input signal is 35-bits
    /* verilator lint_off UNUSEDSIGNAL */
		wire signed [ACC_W-1:0] rounding = (acc + (2 ** (Q-1))) >>> Q; // After 14b shift, a 35b value only has 21 meaningful bits - Proven safe
		/* verilator lint_on UNUSEDSIGNAL */
		wire signed [SHFT-1:0] round_res = rounding[SHFT-1:0];

    // Saturated WIDTH-bit result:  
		wire cond_max = round_res > MAX;
		wire cond_min = round_res < MIN;
		wire signed [WIDTH-1:0] saturated = cond_max ? MAX[WIDTH-1:0]:
																		    cond_min ? MIN[WIDTH-1:0]:
																		    round_res[WIDTH-1:0];


    // Sync/ Async portions
		always @(posedge clk) begin
			if (rst) begin
				out_valid <= 1'b0;
				y 				<= 0;
			  x1 				<= 0;
			  x2				<= 0;
			  y2				<= 0;
			end else if (!in_valid) begin
			out_valid <= 1'b0;
			end else begin
			y <= saturated;
			x2 <= x1;
			x1 <= x;
			y2 <= y;
			out_valid <= 1'b1;
			end
		end

endmodule

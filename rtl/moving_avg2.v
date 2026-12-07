// 2-sample moving average: y = (x[n] + x[n-1]) >>> 1
//
// A low-pass FIR filter (warm-up for the biquad). Spec:
//   - On each rising clock edge:
//       rst high      -> clear stored sample, y and out_valid to 0
//       in_valid high -> y <= average of x and the stored previous sample,
//                        store x as the new previous sample, out_valid <= 1
//       in_valid low  -> out_valid <= 0; y and the stored sample hold
//
// Fixed-point notes:
//   - The sum of two WIDTH-bit numbers needs WIDTH+1 bits.
//   - >>> 1 must be an ARITHMETIC (signed) shift: (-3) >>> 1 = -2.
//
// Run `make test-moving_avg2` from the project root to check your work.

module moving_avg2 #(
    parameter integer WIDTH = 16
) (
    input  wire                    clk,
    input  wire                    rst,
    input  wire                    in_valid,
    input  wire signed [WIDTH-1:0] x,
    output reg                     out_valid,
    output reg  signed [WIDTH-1:0] y
);

    // TODO 1: a register to hold the previous sample, x[n-1]
    reg signed [WIDTH-1:0] x_nm1;

    // TODO 2: the sum x + x[n-1], wide enough that it can't overflow
    /* verilator lint_off UNUSEDSIGNAL */
    wire signed [WIDTH:0] sum = x + x_nm1;
    /* verilator lint_on UNUSEDSIGNAL */

    // TODO 3: an always @(posedge clk) block implementing the spec above
    always @(posedge clk) begin
      if (rst) begin
        x_nm1     <= 0;
        y         <= 0;
        out_valid <= 1'b0;
      end else if (in_valid) begin
        y <= sum[WIDTH:1];  // Explicit truncation for lint warning. Safe & tested in cocotb.
        x_nm1 <= x;
        out_valid <= 1'b1;
      end else begin
        out_valid <= 1'b0;
      end
    end

endmodule

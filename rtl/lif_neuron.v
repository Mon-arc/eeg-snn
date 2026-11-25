// Leaky integrate-and-fire (LIF) neuron.
//
// Each clock cycle where `en` is high:
//   1. leak:      v = v - (v >>> LEAK_SHIFT)   (decays toward 0 by 1/2^LEAK_SHIFT)
//   2. integrate: v = v + in_current
//   3. fire:      if v >= THRESHOLD, output a 1-cycle spike and reset v to 0
//
// Pure portable Verilog: no vendor primitives, so it runs on any FPGA or ASIC flow.

module lif_neuron #(
    parameter integer WIDTH      = 16,   // bits in the membrane potential
    parameter integer LEAK_SHIFT = 4,    // leak = v / 16 per step
    parameter integer THRESHOLD  = 1000
) (
    input  wire                    clk,
    input  wire                    rst,        // synchronous, active high
    input  wire                    en,         // one "time step" per enabled cycle
    input  wire signed [WIDTH-1:0] in_current, // input (e.g. filtered EEG sample)
    output reg                     spike,
    output reg  signed [WIDTH-1:0] v           // membrane potential (exposed for debugging)
);

    // Extra headroom bit so the add can't silently overflow.
    // v_ext / in_ext are explicit sign extensions to WIDTH+1 bits (copy the sign bit on top).
    wire signed [WIDTH:0] v_ext      = {v[WIDTH-1], v};
    wire signed [WIDTH:0] in_ext     = {in_current[WIDTH-1], in_current};
    wire signed [WIDTH:0] leaked     = v_ext - (v_ext >>> LEAK_SHIFT);
    wire signed [WIDTH:0] integrated = leaked + in_ext;

    // Threshold sized to match `integrated`, so the compare is WIDTH+1 bits, not 32.
    localparam signed [WIDTH:0] THRESH = THRESHOLD[WIDTH:0];  // model enforces THRESHOLD < 2^(WIDTH-1)

    always @(posedge clk) begin
        if (rst) begin
            v     <= 0;
            spike <= 1'b0;
        end else if (en) begin
            if (integrated >= THRESH) begin
                v     <= 0;      // reset after firing
                spike <= 1'b1;
            end else begin
                // Clamp at 0 so strong negative input doesn't wrap around.
                v     <= (integrated < 0) ? 0 : integrated[WIDTH-1:0];
                spike <= 1'b0;
            end
        end else begin
            spike <= 1'b0;
        end
    end

endmodule

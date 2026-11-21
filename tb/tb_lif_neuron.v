// Testbench: drive the neuron with three input levels and count spikes.
//   weak input   -> leak wins, potential plateaus below threshold, no spikes
//   medium input -> fires occasionally
//   strong input -> fires often
`timescale 1ns/1ps

module tb_lif_neuron;
    reg               clk = 0;
    reg               rst = 1;
    reg               en  = 0;
    reg  signed [15:0] in_current = 0;
    wire              spike;
    wire signed [15:0] v;

    lif_neuron #(.WIDTH(16), .LEAK_SHIFT(4), .THRESHOLD(1000)) dut (
        .clk(clk), .rst(rst), .en(en),
        .in_current(in_current), .spike(spike), .v(v)
    );

    always #5 clk = ~clk;   // 100 MHz clock

    integer spikes;
    always @(posedge clk) if (spike) spikes = spikes + 1;

    task run_phase(input signed [15:0] level, input integer steps, input [8*8-1:0] name);
        begin
            spikes     = 0;
            in_current = level;
            repeat (steps) @(posedge clk);
            $display("%-8s input=%4d  steps=%0d  spikes=%0d", name, level, steps, spikes);
        end
    endtask

    initial begin
        $dumpfile("sim/lif_neuron.vcd");
        $dumpvars(0, tb_lif_neuron);

        repeat (3) @(posedge clk);
        rst = 0;
        en  = 1;

        run_phase(16'sd40,  200, "weak");    // steady state ~ 40*16 = 640 < 1000
        run_phase(16'sd80,  200, "medium");
        run_phase(16'sd300, 200, "strong");

        $display("done");
        $finish;
    end
endmodule

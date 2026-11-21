"""Bit-exact golden model of rtl/lif_neuron.v.

Every line mirrors a line of the Verilog. If the RTL changes, this must change too,
and the cocotb test (tests/test_lif_neuron.py) will fail until they agree.
"""


def wrap_signed(x: int, width: int) -> int:
    """Keep the low `width` bits and read them as two's complement (what x[WIDTH-1:0] does)."""
    x &= (1 << width) - 1
    return x - (1 << width) if x >> (width - 1) else x


class LifNeuron:
    def __init__(self, width=16, leak_shift=4, threshold=1000):
        max_v = (1 << (width - 1)) - 1
        if not 0 < threshold <= max_v:
            # Above max_v, a sum below threshold can wrap negative when stored back into v.
            raise ValueError(f"threshold must be in 1..{max_v} for width={width}")
        self.width = width
        self.leak_shift = leak_shift
        self.threshold = threshold
        self.reset()

    def reset(self):
        self.v = 0
        self.spike = 0

    def step(self, in_current: int, en: int = 1):
        """One rising clock edge. Returns (spike, v) as they read just after the edge."""
        if not en:
            self.spike = 0                                    # v holds its value
            return self.spike, self.v

        leaked = self.v - (self.v >> self.leak_shift)         # >> on Python ints = arithmetic shift, rounds down
        integrated = leaked + in_current                      # fits in WIDTH+1 bits (checked in __init__)

        if integrated >= self.threshold:
            self.v, self.spike = 0, 1
        else:
            self.v = 0 if integrated < 0 else wrap_signed(integrated, self.width)
            self.spike = 0
        return self.spike, self.v


if __name__ == "__main__":
    # Reproduce the worked examples from docs/project-options.md, section 2.3.
    for level in (50, 100):
        n = LifNeuron()
        print(f"\ninput = {level}")
        print(" step   v before   leak   v after   spike")
        for step in range(1, 41):
            before = n.v
            spike, after = n.step(level)
            if step <= 5 or spike or step % 10 == 0:
                print(f"{step:5d}   {before:8d}   {before >> 4:4d}   {after:7d}   {spike:5d}")

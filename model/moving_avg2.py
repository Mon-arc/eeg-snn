"""Bit-exact golden model of rtl/moving_avg2.v: y = (x[n] + x[n-1]) >>> 1."""


class MovingAvg2:
    def __init__(self, width=16):
        self.width = width
        self.reset()

    def reset(self):
        self.x_prev = 0
        self.y = 0
        self.out_valid = 0

    def step(self, x: int, in_valid: int = 1):
        """One rising clock edge. Returns (out_valid, y) as they read just after the edge."""
        if in_valid:
            total = x + self.x_prev          # needs WIDTH+1 bits: never overflows here (Python ints)
            self.y = total >> 1              # arithmetic shift: rounds toward -infinity, like >>>
            self.x_prev = x
            self.out_valid = 1
        else:
            self.out_valid = 0               # y and x_prev hold
        return self.out_valid, self.y


if __name__ == "__main__":
    # The worked examples from the filter lesson.
    for name, xs in [("fast", [10, -10, 10, -10]), ("slow", [10, 10, 10, 10]),
                     ("rounding", [3, 0, -3, 0])]:
        m = MovingAvg2()
        print(f"{name:9s} x={xs}  y={[m.step(x)[1] for x in xs]}")

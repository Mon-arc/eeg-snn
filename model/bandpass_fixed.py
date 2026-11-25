"""Bit-exact fixed-point model of the bandpass filter (cascade of Direct Form I biquads).

This is the golden model the biquad RTL must match. Every operation is integer-only and
maps directly onto hardware: multiply, add, shift, compare.

Number formats
--------------
  x, y (input/output)   IO_BITS signed integers, 1 LSB = LSB_UV microvolts
  coefficients          Q2.14: 16-bit signed, value = int / 2^14, range [-2, +2)
  y1, y2 (feedback)     STATE_BITS signed, with F = STATE_BITS - IO_BITS extra fraction bits
  accumulator           full precision, never rounded until the end (width reported by acc_bits())
"""

Q = 14                 # coefficient fraction bits (Q2.14)
COEF_BITS = 16
LSB_UV = 0.195         # microvolts per input count (typical recording chip ADC)


def quantize_coeffs(sos):
    """Float SOS rows [b0 b1 b2 1 a1 a2] -> list of integer (b0, b1, b2, a1, a2) in Q2.14."""
    lo, hi = -(1 << (COEF_BITS - 1)), (1 << (COEF_BITS - 1)) - 1
    out = []
    for row in sos:
        b0, b1, b2, a0, a1, a2 = row
        assert a0 == 1.0, "SOS must be normalized (a0 = 1)"
        ints = tuple(int(round(c * (1 << Q))) for c in (b0, b1, b2, a1, a2))
        for c, ci in zip((b0, b1, b2, a1, a2), ints):
            if not lo <= ci <= hi:
                raise ValueError(f"coefficient {c:+.6f} -> {ci} does not fit in Q2.{Q} "
                                 f"({lo}..{hi}); rescale the section")
        out.append(ints)
    return out


def round_shift(v, s):
    """Divide by 2^s, rounding to nearest (ties toward +inf). Hardware: add 2^(s-1), then >>> s."""
    return (v + (1 << (s - 1))) >> s if s > 0 else v


def saturate(v, bits):
    """Clamp to the signed range of `bits` instead of wrapping around."""
    lo, hi = -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return lo if v < lo else hi if v > hi else v


class BiquadFixed:
    def __init__(self, coeffs, io_bits=16, state_bits=16):
        assert state_bits >= io_bits
        self.b0, self.b1, self.b2, self.a1, self.a2 = coeffs
        self.io_bits = io_bits
        self.state_bits = state_bits
        self.F = state_bits - io_bits          # extra fraction bits kept in the feedback
        self.reset()

    def reset(self):
        self.x1 = self.x2 = 0                  # past inputs  (io_bits)
        self.y1 = self.y2 = 0                  # past outputs (state_bits, scaled by 2^F)
        self.sat_events = 0

    def step(self, x):
        # Feed-forward products are scaled up by 2^F so they line up with the
        # feedback products, whose y values already carry F extra fraction bits.
        acc = ((self.b0 * x + self.b1 * self.x1 + self.b2 * self.x2) << self.F) \
              - self.a1 * self.y1 - self.a2 * self.y2

        y_state = round_shift(acc, Q)                       # back to state units (one rounding)
        y_sat = saturate(y_state, self.state_bits)
        self.sat_events += y_sat != y_state
        y_out = saturate(round_shift(y_sat, self.F), self.io_bits)

        self.x2, self.x1 = self.x1, x
        self.y2, self.y1 = self.y1, y_sat
        return y_out

    def acc_bits(self):
        """Accumulator width needed so the sum can never overflow."""
        prod_ff = self.io_bits + COEF_BITS + self.F         # (16-bit x) * (16-bit b) << F
        prod_fb = self.state_bits + COEF_BITS               # (state y) * (16-bit a)
        return max(prod_ff, prod_fb) + 3                    # sum of 5 terms: +3 guard bits


class BandpassFixed:
    def __init__(self, sos, io_bits=16, state_bits=16):
        self.coeffs = quantize_coeffs(sos)
        self.sections = [BiquadFixed(c, io_bits, state_bits) for c in self.coeffs]

    def reset(self):
        for s in self.sections:
            s.reset()

    def step(self, x):
        for s in self.sections:
            x = s.step(x)
        return x

    def run(self, xs):
        return [self.step(int(x)) for x in xs]

    @property
    def sat_events(self):
        return sum(s.sat_events for s in self.sections)

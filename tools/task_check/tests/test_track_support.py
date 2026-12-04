"""free_fall reads support and motion, energy_gain skips pushes (the faults a pilot task of 2026-12-04 found):
the grader's tracks.py, carried here as it is."""
import unittest

from task_check import tracks

G, DT = 9.81, 1 / 30


def raw(t, z, vz, contacts, supported=None, pushed=None, x=0.0):
    """A plugin row in metres, z up ([t, x, y, z, vx, vy, vz, contacts, input, wx, wy, wz, mass(, supported, pushed)])."""
    base = [t, x, 0.0, z, 0.0, 0.0, vz, contacts, 0, 0.0, 0.0, 0.0, 1.0]
    return base + ([supported, pushed] if supported is not None else [])


class Support(unittest.TestCase):
    def test_a_stack_gliding_down_together_by_script_fails_free_fall(self):
        rows = [raw(i * DT, 3 - 2 * i * DT, -2.0, 1, 0, 0) for i in range(30)]
        self.assertAlmostEqual(tracks.reduce("free_fall", tracks.frames(rows, 2, 1.0), G), 1.0, delta=0.01)
        self.assertEqual(tracks.reduce("free_fall", tracks.frames([r[:13] for r in rows], 2, 1.0), G), 0.0)

    def test_a_stack_riding_on_something_and_a_body_lying_still_are_never_in_flight(self):
        riding = [raw(i * DT, 1.0, 0.0, 1, 1, 1, x=2 * i * DT) for i in range(30)]
        still = [raw(i * DT, 0.25, 0.0, 0, 0, 0) for i in range(30)]
        self.assertEqual(tracks.reduce("free_fall", tracks.frames(riding, 2, 1.0), G), 0.0)
        self.assertEqual(tracks.reduce("free_fall", tracks.frames(still, 2, 1.0), G), 0.0)

    def test_energy_from_a_push_is_never_a_gain(self):
        def hop(pushed):
            out = []
            for i in range(40):
                t = i * DT
                if i < 10:
                    out.append(raw(t, 0.25, 0.0, 1, 1, 0))
                elif i < 12:
                    out.append(raw(t, 0.25, 3.13, 2, 1, pushed))
                else:
                    s = (i - 11) * DT
                    z = 0.25 + 3.13 * s - G * s * s / 2
                    out.append(raw(t, max(z, 0.25), 3.13 - G * s if z > 0.25 else 0.0, 0 if z > 0.25 else 1,
                                   0 if z > 0.25 else 1, 0))
            return tracks.frames(out, 2, 1.0)
        self.assertEqual(tracks.reduce("energy_gain", hop(1), G), 0.0)
        self.assertGreater(tracks.reduce("energy_gain", hop(0), G), 4)


if __name__ == "__main__":
    unittest.main()

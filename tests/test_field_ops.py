"""Special fields read like plain values: compare, add, assign without .val, repr shows the value."""
import unittest

from projects.example_project.messages import comut


class FieldOpsTests(unittest.TestCase):
    def test_without_val(self):
        m = comut(1, 2, 0x21)
        m.messageCounter = 7
        self.assertEqual(m.messageCounter.val, 7)
        self.assertTrue(m.messageCounter == 7 and m.messageCounter != 8)
        self.assertTrue(m.messageCounter < 8 and m.messageCounter <= 7 and m.messageCounter > 6
                        and m.messageCounter >= 7)
        self.assertEqual((m.messageCounter + 1, 1 + m.messageCounter, m.messageCounter - 2, 10 - m.messageCounter),
                         (8, 8, 5, 3))
        self.assertEqual(repr(m.messageCounter), "7")
        with self.assertRaises(TypeError):
            hash(m.messageCounter)

    def test_compare_two_fields(self):
        a, b = comut(1, 2, 0x21), comut(1, 2, 0x21)
        a.messageCounter, b.messageCounter = 3, 4
        self.assertTrue(a.messageCounter < b.messageCounter)
        self.assertEqual(b.messageCounter - a.messageCounter, 1)


if __name__ == "__main__":
    unittest.main()

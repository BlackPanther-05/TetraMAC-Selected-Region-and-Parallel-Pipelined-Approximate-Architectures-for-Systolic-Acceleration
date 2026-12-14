import bisect
import math
from pathlib import Path
import random
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from format_reference import float_product,numeric,rshift_rne

class FormatReferenceTests(unittest.TestCase):
    def test_integer_ties(self):
        self.assertEqual(rshift_rne(24,4),2)
        self.assertEqual(rshift_rne(40,4),2)
        self.assertEqual(rshift_rne(41,4),3)
    def test_fp32_against_host_correct_rounding(self):
        rng=random.Random(42)
        for _ in range(20000):
            a,b=rng.getrandbits(32),rng.getrandbits(32)
            if ((a>>23)&255)==255 or ((b>>23)&255)==255:continue
            product=numeric(a,8,23)*numeric(b,8,23)
            try: expected=struct.unpack('!I',struct.pack('!f',product))[0]
            except OverflowError: expected=0xff800000 if product<0 else 0x7f800000
            self.assertEqual(float_product(a,b),expected)
    def test_fp8_all_pairs_against_nearest_enumeration(self):
        values=[numeric(bits,4,3,True) for bits in range(127)]
        for a in range(256):
            for b in range(256):
                if (a&127)==127 or (b&127)==127:expected=127
                else:
                    value=abs(numeric(a,4,3,True)*numeric(b,4,3,True))
                    index=bisect.bisect_left(values,value)
                    candidates=[v for v in (index-1,index) if 0<=v<len(values)]
                    nearest=min(candidates,key=lambda k:(abs(values[k]-value),k&1))
                    expected=(((a^b)&128)|nearest)
                self.assertEqual(float_product(a,b,4,3,True),expected)
    def test_specials(self):
        self.assertEqual(float_product(0x80000000,0x3f800000),0x80000000)
        self.assertEqual(float_product(0,0x7f800000),0x7fc00000)
        self.assertEqual(float_product(0x7f800000,0xbf800000),0xff800000)
        self.assertEqual(float_product(1,0x3f800000),1)
        self.assertEqual(float_product(1,0x5f000000),0x14800000)

if __name__=='__main__':unittest.main()

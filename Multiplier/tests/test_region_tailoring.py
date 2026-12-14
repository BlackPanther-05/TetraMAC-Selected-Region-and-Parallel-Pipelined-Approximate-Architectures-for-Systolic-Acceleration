"""Check precision policy on independent held-out operand populations."""
import unittest
import numpy as np


def model(x, y, adaptive):
    scale = 1 << 23
    cx = np.where(x < scale//2, scale//4, 3*scale//4)
    cy = np.where(y < scale//2, scale//4, 3*scale//4)
    dx, dy = x-cx, y-cy
    sx = np.where(x < scale//2,15,16) if adaptive else np.full(len(x),16)
    sy = np.where(y < scale//2,15,16) if adaptive else np.full(len(y),16)
    qx = (np.abs(dx)+(1 << (sx-1))) >> sx
    qy = (np.abs(dy)+(1 << (sy-1))) >> sy
    numerator = (scale+cy)*(scale+x)+(scale+cx)*(scale+y)-(scale+cx)*(scale+cy)
    correction = qx*qy*(1 << (sx+sy))
    result = (numerator+np.where(dx*dy<0,-correction,correction))//scale
    exact = (scale+x)*(scale+y)
    errors = 100*(result*scale-exact)/exact
    return result, errors


class TailoringTests(unittest.TestCase):
    def test_held_out_regions_and_symmetry(self):
        rng = np.random.default_rng(81273)
        x=rng.integers(0,1<<23,200000,dtype=np.int64)
        y=rng.integers(0,1<<23,200000,dtype=np.int64)
        before,old_error=model(x,y,False)
        after,new_error=model(x,y,True)
        region=2*(x >= (1<<22))+(y >= (1<<22))
        for i in (0,1,2):
            self.assertLess(np.mean(abs(new_error[region==i])),np.mean(abs(old_error[region==i])))
        np.testing.assert_array_equal(after[region==3],before[region==3])
        np.testing.assert_array_equal(after,model(y,x,True)[0])
        self.assertLess(np.mean(abs(new_error)),.8*np.mean(abs(old_error)))

    def test_all_tep_centers_are_exact(self):
        quarter=1<<21
        x=np.array([quarter,quarter,3*quarter,3*quarter],dtype=np.int64)
        y=np.array([quarter,3*quarter,quarter,3*quarter],dtype=np.int64)
        _,error=model(x,y,True)
        np.testing.assert_array_equal(error,np.zeros(4))


if __name__ == '__main__':
    unittest.main()

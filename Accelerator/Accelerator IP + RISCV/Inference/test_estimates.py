import unittest
from run_estimates import project_times

class ProjectionTests(unittest.TestCase):
    def test_zero_offload_is_no_speedup(self):
        cpu,low,high=project_times(100,0,10,1,.25,2,0,10,20)
        self.assertEqual(cpu,low)
        self.assertEqual(cpu,high)

    def test_unaccelerated_work_limits_speedup(self):
        cpu,low,high=project_times(100,100,10,1,.25,1,1,0,0)
        self.assertAlmostEqual(cpu/low,4)
        self.assertEqual(low,high)

    def test_mmio_cost_can_make_offload_slower(self):
        cpu,low,high=project_times(100,100,10,1,0,1,10,200,300)
        self.assertEqual(cpu,1000)
        self.assertEqual(low,2000)
        self.assertEqual(high,3000)

    def test_cpu_clock_scales_only_cpu_work(self):
        cpu,low,high=project_times(100,50,10,2,0,1,2,20,30)
        self.assertEqual((cpu,low,high),(500,290,310))

if __name__=='__main__':unittest.main()

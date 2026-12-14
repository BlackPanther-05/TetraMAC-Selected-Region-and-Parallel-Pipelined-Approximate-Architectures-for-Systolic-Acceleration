"""Storage lifecycle tests use mocked tools; no synthesis or simulation runs."""
import csv
import io
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import run_fpga_synthesis as flow


class StorageLifecycleTests(unittest.TestCase):
    def make_run(self,base):
        fpga=base/'FPGA';work=fpga/'work/device/job/run';work.mkdir(parents=True)
        reports=fpga/'reports/device/job/run'
        image=fpga/'images/device/job/run/placed_and_routed.png';image.parent.mkdir(parents=True);image.write_bytes(b'png')
        (work/'power.rpt').write_text('accepted power report')
        (work/'manifest.json').write_text('{}')
        (work/'wave.vcd').write_text('large waveform')
        activity=work/'activity';activity.mkdir();(activity/'sim.wdb').write_bytes(b'large cache')
        (activity/'xsim.log').write_text('diagnostics')
        row=dict(job='test/fpga/device/without_dsp',record_type='fpga',status='fpga_passed',fpga_status='passed',
            fpga_work_dir=str(work),fpga_report_dir=str(reports),fpga_power_report=str(work/'power.rpt'),
            fpga_image=str(image),fpga_checkpoint=str(work/'routed.dcp'),fpga_saif_file=str(work/'activity/routed.saif'))
        return fpga,work,reports,image,row

    def test_report_and_csv_commit_precede_deletion(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);fpga,work,reports,image,row=self.make_run(base)
            comparison=base/'comparison.csv'
            original=flow.shutil.rmtree
            def delete(path,*args,**kwargs):
                self.assertTrue((reports/'power.rpt').exists())
                with comparison.open() as f:record=list(csv.DictReader(f))[0]
                self.assertEqual(record['fpga_cleanup_status'],'pending')
                self.assertTrue(image.exists())
                return original(path,*args,**kwargs)
            with patch.object(flow,'FPGA',fpga),patch.object(flow.shutil,'rmtree',side_effect=delete):
                flow.commit_and_cleanup(row,comparison)
            self.assertFalse(work.exists());self.assertTrue(image.exists())
            self.assertTrue((reports/'activity/xsim.log').exists())
            self.assertFalse((reports/'wave.vcd').exists())
            self.assertFalse((reports/'activity/sim.wdb').exists())
            with comparison.open() as f:record=list(csv.DictReader(f))[0]
            self.assertEqual(record['fpga_cleanup_status'],'deleted')
            self.assertEqual(record['fpga_checkpoint'],'')
            self.assertEqual(record['fpga_saif_file'],'')
            self.assertEqual(record['fpga_power_report'],str(reports/'power.rpt'))

    def test_csv_failure_retains_workspace(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);fpga,work,_,_,row=self.make_run(base)
            with patch.object(flow,'FPGA',fpga),patch.object(flow,'update_comparison',side_effect=OSError('disk error')):
                with self.assertRaises(OSError):flow.commit_and_cleanup(row,base/'comparison.csv')
            self.assertTrue((work/'wave.vcd').exists())

    def test_cleanup_failure_is_recorded_and_stops_queue(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);fpga,work,_,_,row=self.make_run(base);comparison=base/'comparison.csv'
            with patch.object(flow,'FPGA',fpga),patch.object(flow.shutil,'rmtree',side_effect=OSError('busy')):
                with self.assertRaises(RuntimeError):flow.commit_and_cleanup(row,comparison)
            self.assertTrue(work.exists())
            with comparison.open() as f:record=list(csv.DictReader(f))[0]
            self.assertEqual(record['fpga_cleanup_status'],'failed')

    def test_cleanup_refuses_outside_workspace(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);fpga,_,_,_,row=self.make_run(base)
            row['fpga_work_dir']=str(base/'other');(base/'other').mkdir()
            with patch.object(flow,'FPGA',fpga):
                with self.assertRaises(ValueError):flow.commit_and_cleanup(row,base/'comparison.csv')
            self.assertTrue((base/'other').exists())

    def test_failed_tool_run_also_preserves_diagnostics_and_cleans(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);fpga,work,reports,_,row=self.make_run(base)
            row.update(fpga_status='failed',status='fpga_failed',fpga_error='Power validation failed')
            with patch.object(flow,'FPGA',fpga):flow.commit_and_cleanup(row,base/'comparison.csv')
            self.assertFalse(work.exists());self.assertTrue((reports/'activity/xsim.log').exists())
            with (base/'comparison.csv').open() as f:record=list(csv.DictReader(f))[0]
            self.assertEqual(record['fpga_status'],'failed')

    def test_only_best_trial_keeps_implementation_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def tool(args,script,cfg,td,name):
                (td/'project').mkdir();(td/'project/cache').write_text('cache')
                for suffix in ('dcp','v','sdf'):(td/f'routed.{suffix}').write_text('large')
                (td/'timing_summary.rpt').write_text('timing evidence')
            def metrics(td):
                period=float(td.name.rsplit('_',1)[1][:-2])
                return dict(period_ns=period,timing_passed=period>=2,dsps=0,wns_ns=period-2,whs_ns=.1)
            args=SimpleNamespace(min_period=1,max_period=8,max_trials=4,period_tolerance=.1,threads=1)
            with patch.object(flow,'vivado',side_effect=tool),patch.object(flow,'read_metrics',side_effect=metrics),patch('sys.stdout',new=io.StringIO()):
                best=flow.search(dict(job='test'),dict(part='test',xdc='constraints/test.xdc',initial_period_ns=4),
                    'without_dsp',root,[],args)
            dcps=list(root.rglob('*.dcp'))
            self.assertEqual(dcps,[Path(best['directory'])/'routed.dcp'])
            self.assertEqual(len(list(root.rglob('timing_summary.rpt'))),4)

    def test_main_completes_cleanup_before_next_execute(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);events=[]
            selected=list(flow.jobs())[:2]
            def execute(task,args,prior):
                job=task[0]['job'];events.append(('execute',job))
                return dict(job=job,fpga_status='passed')
            def commit(row,comparison):events.append(('commit_cleanup',row['job']))
            argv=['runner','--jobs','1','--boards','artix35t','--comparison',str(base/'comparison.csv')]
            with patch.object(flow,'FPGA',base/'FPGA'),patch.object(flow,'jobs',return_value=selected),\
                 patch.object(flow,'execute',side_effect=execute),patch.object(flow,'commit_and_cleanup',side_effect=commit),\
                 patch.object(flow.shutil,'which',return_value='/fake/vivado'),patch.object(sys,'argv',argv),\
                 patch('sys.stdout',new=io.StringIO()):
                self.assertEqual(flow.main(),0)
            self.assertEqual([e[0] for e in events],['execute','commit_cleanup','execute','commit_cleanup'])

    def test_eighteen_jobs_overlap_and_slots_reuse_only_after_commit(self):
        barrier=threading.Barrier(18)
        lock=threading.Lock();state={'active':0,'peak':0,'committed':0}
        def execute(task,args,prior):
            with lock:
                state['active']+=1
                state['peak']=max(state['peak'],state['active'])
            if task<18:barrier.wait(timeout=5)
            return dict(job=str(task),fpga_status='passed')
        def commit(row,comparison):
            with lock:
                self.assertLessEqual(state['active'],18)
                state['active']-=1;state['committed']+=1
        args=SimpleNamespace(jobs=18,prepare_only=False,comparison='unused')
        with patch.object(flow,'execute',side_effect=execute),patch.object(flow,'commit_and_cleanup',side_effect=commit),\
             patch('sys.stdout',new=io.StringIO()):
            self.assertEqual(flow.run_queue(list(range(24)),args,{}),(0,False))
        self.assertEqual(state,{'active':0,'peak':18,'committed':24})

    def test_persistence_failure_does_not_schedule_more_jobs(self):
        started=[];barrier=threading.Barrier(2)
        def execute(task,args,prior):
            started.append(task);barrier.wait(timeout=5)
            return dict(job=str(task),fpga_status='passed')
        args=SimpleNamespace(jobs=2,prepare_only=False,comparison='unused')
        with patch.object(flow,'execute',side_effect=execute),\
             patch.object(flow,'commit_and_cleanup',side_effect=OSError('disk full')),\
             patch('sys.stdout',new=io.StringIO()):
            with self.assertRaises(RuntimeError):flow.run_queue(list(range(5)),args,{})
        self.assertEqual(sorted(started),[0,1])

    def test_reset_keeps_simulation_and_configuration(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);fpga=base/'FPGA';(fpga/'constraints').mkdir(parents=True)
            (fpga/'constraints/test.xdc').write_text('clock constraints')
            (fpga/'work').mkdir();(fpga/'work/cache.wdb').write_text('cache')
            comparison=base/'comparison.csv'
            flow.update_comparison(comparison,[dict(job='sim',status='passed')])
            flow.update_comparison(comparison,[dict(job='old/fpga',record_type='fpga')],kind='fpga')
            with patch.object(flow,'FPGA',fpga):flow.reset_generated_outputs(comparison)
            self.assertTrue((fpga/'constraints/test.xdc').exists());self.assertFalse((fpga/'work').exists())
            with comparison.open() as f:rows=list(csv.DictReader(f))
            self.assertEqual([r['job'] for r in rows],['sim'])


if __name__=='__main__':unittest.main()

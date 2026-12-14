"""Verify activity provenance and clock matching for the systolic launcher."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_systolic_arrays import activity_entries, digest


class SystolicActivityTests(unittest.TestCase):
    def test_relocation_clock_scaling_and_stale_rejection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'Accelerator/MAC/RTL/mac.v'
            source.parent.mkdir(parents=True)
            source.write_text('module mac; endmodule\n')
            folder = root / 'Accelerator/Systollic_Array/build_smoke/example'
            folder.mkdir(parents=True)
            vcd = folder / 'activity.vcd'
            vcd.write_text('$timescale 1ps $end\n#0\n#500\n#1000\n')
            manifest = dict(result=dict(status='passed', stream_status='passed', clock_period_ns=1),
                            sources={'/old/checkout/Accelerator/MAC/RTL/mac.v': digest(source)},
                            vcd_sha256=digest(vcd))
            (folder / 'manifest.json').write_text(json.dumps(manifest))
            entries = activity_entries(root, root / 'output', 5)
            scaled = Path(entries['array_example']['path']).read_text()
            self.assertIn('#2500\n#5000\n', scaled)
            self.assertEqual(vcd.read_text(), '$timescale 1ps $end\n#0\n#500\n#1000\n')
            vcd.write_text(vcd.read_text() + '#1500\n')
            self.assertEqual(activity_entries(root, root / 'output', 5), {})
            manifest['vcd_sha256'] = digest(vcd)
            (folder / 'manifest.json').write_text(json.dumps(manifest))
            source.write_text('module changed; endmodule\n')
            self.assertEqual(activity_entries(root, root / 'output', 5), {})


if __name__ == '__main__':
    unittest.main()

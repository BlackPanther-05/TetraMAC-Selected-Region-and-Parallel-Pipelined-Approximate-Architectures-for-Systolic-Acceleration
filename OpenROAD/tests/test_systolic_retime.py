"""Keep local multiplier operand flops intact through arithmetic retiming."""
import json
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asap7_flow as flow


class SystolicRetimingTests(unittest.TestCase):
    def test_parameter_metadata_targets_top_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'netlist.v'
            original = ('module helper(input a, output y); assign y=a; endmodule\n'
                        'module systolic_stream(input clk);\n'
                        'parameter FORMAT = 4;\nendmodule\n')
            path.write_text(original)
            parameters = dict(FORMAT=4, SIZE=8, TILE=1)
            flow.restore_top_parameters(path, 'systolic_stream', parameters)
            restored = path.read_text()
            self.assertTrue(restored.startswith(original.split('module systolic_stream')[0]))
            for key in parameters:
                self.assertEqual(restored.count('parameter '+key+' ='), 1)
            flow.restore_top_parameters(path, 'systolic_stream', parameters)
            self.assertEqual(path.read_text(), restored)

    @unittest.skipUnless(shutil.which('yosys'), 'Yosys required')
    def test_operand_boundary_survives_retiming_and_final_flatten(self):
        job = next(j for j in flow.discover('systems')
                   if j.name == 'stream_proposed_2x2_fp32')
        args = SimpleNamespace(yosys='yosys', retime=True, clock_period_ns=1.,
                               corner='TC', utilization=35, place_density=.60,
                               threads=2, ram_words=4096)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            flow.prepare(job, args, folder)
            netlist = folder/'inputs/systolic_stream.v'
            output = folder/'netlist.json'
            script = (f'read_verilog {flow.yosys_quote(netlist)}; '
                      'hierarchy -check -top systolic_stream; proc; opt_clean; '
                      f'write_json {flow.yosys_quote(output)}')
            flow.run_command(['yosys', '-Q', '-T', '-p', script], folder/'json.log')
            modules = json.loads(output.read_text())['modules']
            self.assertEqual(set(modules), {'systolic_stream'})
            module = modules['systolic_stream']
            flop_outputs = {bit for cell in module['cells'].values()
                            if cell['type'] == '$dff'
                            for bit in cell['connections']['Q']}
            boundaries = [net['bits'] for name, net in module['netnames'].items()
                          if name.endswith(('operand_stage.A_q', 'operand_stage.B_q'))]
            # Four scalar PEs, two 32-bit operand buses per PE.
            self.assertEqual(len(boundaries), 8)
            for bits in boundaries:
                self.assertEqual(len(bits), 32)
                self.assertTrue(set(bits) <= flop_outputs)


if __name__ == '__main__':
    unittest.main()

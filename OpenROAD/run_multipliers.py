#!/usr/bin/env python3
"""Run every packaged baseline, SOTA and proposed multiplier through ASAP7 ORFS."""
from asap7_flow import main

if __name__ == '__main__':
    raise SystemExit(main('multiplier'))

#!/usr/bin/env python3
"""Draw the actual four-computation approx_t public interface as a black box."""
import os
os.environ.setdefault('MPLCONFIGDIR', '/tmp/approx_multiplier_documentation_mpl')
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch

OUT = Path(__file__).resolve().parent / 'figures'
plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':11,
                     'pdf.fonttype':42, 'svg.fonttype':'none'})


def main():
    fig, ax = plt.subplots(figsize=(12,9))
    fig.subplots_adjust(left=.025,right=.975,bottom=.025,top=.975)
    ax.set(xlim=(0,120),ylim=(0,100))
    ax.axis('off')
    ax.text(60,97,'Four-computation Approx-T multiplier',ha='center',weight='bold',fontsize=18)
    ax.text(60,93,'Four independent operand pairs → four independent results',ha='center',fontsize=12)
    ax.add_patch(Rectangle((44,20),42,68,facecolor='0.96',edgecolor='black',linewidth=1.8))
    ax.text(65,84.5,'approx_t  #(WIDTH = W)',ha='center',weight='bold',fontsize=12)
    centers=['(1.25, 1.25)','(1.25, 1.75)','(1.75, 1.25)','(1.75, 1.75)']
    for i,y in enumerate([74,59,44,29]):
        for label,yy in [(f'x{i} [W−2:0]',y+2.5),(f'y{i} [W−2:0]',y-2.5)]:
            ax.text(1,yy,label,va='center',fontsize=10.5)
            ax.add_patch(FancyArrowPatch((32,yy),(44,yy),arrowstyle='-|>',mutation_scale=12,linewidth=1.1,color='black'))
        ax.text(65,y+1.3,f'Channel {i}',ha='center',weight='bold',fontsize=12)
        ax.text(65,y-2.6,f'Fixed TEP {centers[i]}',ha='center',fontsize=10)
        ax.add_patch(FancyArrowPatch((86,y),(99,y),arrowstyle='-|>',mutation_scale=12,linewidth=1.2,color='black'))
        ax.text(101,y,f'f{i} [2W−1:0]',va='center',fontsize=11)
    ax.text(60,15,'Channel mapping: (x0, y0) → f0;  (x1, y1) → f1;  (x2, y2) → f2;  (x3, y3) → f3',ha='center',fontsize=11)
    ax.text(60,10.7,'Normalized inputs: Xᵢ = 1 + xᵢ/S,  Yᵢ = 1 + yᵢ/S;   S = 2^(W−1)',ha='center',fontsize=11)
    ax.text(60,6.7,'Decode each output as fᵢ/S ≈ Xᵢ × Yᵢ. All channels evaluate simultaneously.',ha='center',fontsize=11)
    ax.text(60,2.7,'Combinational core: no configuration, clock, reset or valid ports; allow settling time.',ha='center',fontsize=10)
    OUT.mkdir(exist_ok=True)
    for suffix in ('svg','pdf','png'):
        fig.savefig(OUT/f'four_computation_black_box.{suffix}',dpi=220,facecolor='white')
    plt.close(fig)
    print(OUT/'four_computation_black_box.png')


if __name__=='__main__':
    main()

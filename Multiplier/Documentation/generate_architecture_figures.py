#!/usr/bin/env python3
"""Editable, vector-native architecture figures. No hardware tools are launched."""
import os
os.environ.setdefault('MPLCONFIGDIR', '/tmp/approx_multiplier_documentation_mpl')
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch

OUT = Path(__file__).resolve().parent / 'figures'
plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':9,
                     'pdf.fonttype':42, 'ps.fonttype':42, 'svg.fonttype':'none',
                     'axes.linewidth':0.8})


def canvas(height):
    fig = plt.figure(figsize=(7.25,height))
    ax = fig.add_axes([0.015,0.02,0.97,0.96])
    ax.set(xlim=(0,100),ylim=(0,height*13))
    ax.axis('off')
    return fig, ax


def box(ax,x,y,w,h,label,shade='0.95',size=9):
    ax.add_patch(Rectangle((x,y),w,h,facecolor=shade,edgecolor='black',linewidth=.85))
    ax.text(x+w/2,y+h/2,label,ha='center',va='center',fontsize=size,linespacing=1.4)


def arrow(ax,start,end,label=None):
    ax.add_patch(FancyArrowPatch(start,end,arrowstyle='-|>',mutation_scale=9,linewidth=.85,color='black'))
    if label:
        ax.text((start[0]+end[0])/2,(start[1]+end[1])/2+1.4,label,ha='center',fontsize=8)


def save(fig,name):
    OUT.mkdir(exist_ok=True)
    for suffix in ['svg','pdf','png']:
        fig.savefig(OUT/f'{name}.{suffix}',dpi=300,facecolor='white')
    plt.close(fig)


def variants():
    fig,ax=canvas(6.9)
    ax.text(1,86,'(a) Original proposed: one fixed center',weight='bold')
    box(ax,20,71,57,11,'Single-TEP core\ncenter (1.5, 1.5)')
    ax.text(1,76.5,'x, y',va='center');arrow(ax,(9,76.5),(20,76.5))
    arrow(ax,(77,76.5),(89,76.5));ax.text(91,76.5,'f',va='center')
    ax.text(1,63,'(b) Selected four-region core: one pair, one result',weight='bold')
    box(ax,20,47,57,11,'Region selection + shared correction\nnearest of four TEPs')
    ax.text(1,52.5,'x, y',va='center');arrow(ax,(9,52.5),(20,52.5))
    arrow(ax,(77,52.5),(89,52.5));ax.text(91,52.5,'f',va='center')
    ax.text(1,39,'(c) Four-computation core: independent fixed-center lanes',weight='bold')
    for i,y in enumerate([28,19,10,1]):
        center=[('(1.25, 1.25)'),('(1.25, 1.75)'),('(1.75, 1.25)'),('(1.75, 1.75)')][i]
        box(ax,20,y,57,7,f'Lane {i}: fixed center {center}')
        ax.text(0,y+3.5,f'x{i}, y{i}',va='center');arrow(ax,(10,y+3.5),(20,y+3.5))
        arrow(ax,(77,y+3.5),(89,y+3.5));ax.text(91,y+3.5,f'f{i}',va='center')
    save(fig,'architecture_variants')


def region_map():
    fig,ax=plt.subplots(figsize=(3.5,3.5))
    fig.subplots_adjust(left=.18,right=.97,bottom=.17,top=.95)
    for rx in [0,1]:
        for ry in [0,1]:
            x,y=1+.5*rx,1+.5*ry
            ax.add_patch(Rectangle((x,y),.5,.5,facecolor=str(.96-.10*(rx+ry)),edgecolor='black',linewidth=.8))
            cx,cy=x+.25,y+.25
            ax.plot(cx,cy,'ko',markersize=4)
            ax.text(cx,cy+.11,f'R{2*rx+ry} ({rx}{ry})',ha='center',fontsize=9)
            ax.text(cx,cy-.10,f'({cx:.2f}, {cy:.2f})',ha='center',fontsize=8)
    ax.plot(1.5,1.5,marker='x',color='black',markersize=7)
    ax.set(xlim=(1,2),ylim=(1,2),xticks=[1,1.5,2],yticks=[1,1.5,2],xlabel='Normalized operand X',ylabel='Normalized operand Y',aspect='equal')
    save(fig,'region_map')


def selected():
    fig,ax=canvas(6.5)
    ax.text(1,80,'Selected-region normalized core (WIDTH = 24)',weight='bold')
    box(ax,1,63,23,10,'Fraction inputs x, y\nX = 1 + x/S')
    box(ax,34,63,28,10,'Region bits rₓ, rᵧ\nlocal fractions u, v')
    arrow(ax,(24,68),(34,68))
    box(ax,1,39,38,14,'Local distance magnitudes\nround to 1/256 or 1/128\naccording to region bits')
    box(ax,56,39,42,14,'Selected Taylor base terms\n5(u+v)/4, rᵧu/2, rₓv/2\nand region constant kS/16')
    arrow(ax,(40,63),(20,53));arrow(ax,(56,63),(76,53))
    box(ax,1,19,38,11,'6 × 6 low-part product\n+ endpoint shifts; restore sign')
    arrow(ax,(20,39),(20,30))
    box(ax,56,19,42,11,'Aligned base + signed correction\ncarry-save compression tree')
    arrow(ax,(77,39),(77,30));arrow(ax,(39,24.5),(56,24.5))
    box(ax,56,1,42,10,'One final carry-propagating adder\nremove guard bits → result f')
    arrow(ax,(77,19),(77,11))
    ax.text(1,8,'S = 2^(WIDTH−1)\nOne input pair and one result.\nWIDTH=8 uses the retained 5×5 path.',fontsize=8,va='center',linespacing=1.5)
    save(fig,'selected_region_datapath')


def fixed_lane():
    fig,ax=canvas(4.0)
    ax.text(1,48,'One independent fixed-TEP lane (four copies in the quad)',weight='bold')
    box(ax,1,31,22,10,'Independent xᵢ, yᵢ\nfull input domain')
    box(ax,32,31,31,10,'Signed distances\nto fixed center cᵢ')
    box(ax,72,31,26,10,'Quantize distances\nper-axis step')
    arrow(ax,(23,36),(32,36));arrow(ax,(63,36),(72,36))
    box(ax,1,9,28,13,'Fixed-coefficient\nTaylor base\ncᵧX + cₓY − cₓcᵧ')
    box(ax,38,9,28,13,'Signed quantized\ndistance product\nwide intermediates')
    box(ax,75,9,23,13,'Add and rescale\nformat conversion\nindependent fᵢ')
    arrow(ax,(12,31),(12,22));arrow(ax,(85,31),(52,22))
    arrow(ax,(66,15.5),(75,15.5))
    ax.plot([15,15,87],[9,4,4],color='black',linewidth=.85)
    arrow(ax,(87,4),(87,9))
    ax.text(49,5.5,'Taylor base addend',ha='center',fontsize=8)
    save(fig,'fixed_lane_datapath')


def fpga_flow():
    fig,ax=canvas(6.4)
    ax.text(1,79,'(a) Registered out-of-context timing benchmark',weight='bold')
    for x,w,t in [(1,21,'Input registers'),(34,32,'Combinational DUT\n1 or 4 products/cycle'),(78,21,'Output registers')]:
        box(ax,x,61,w,11,t)
    arrow(ax,(22,66.5),(34,66.5));arrow(ax,(66,66.5),(78,66.5))
    ax.plot([11.5,88.5],[57,57],color='black',linewidth=.8)
    ax.plot([11.5,11.5],[57,61],color='black',linewidth=.8)
    ax.plot([88.5,88.5],[57,61],color='black',linewidth=.8)
    ax.text(50,53,'Shared constrained clock; DUT itself is combinational',ha='center',fontsize=8)
    ax.text(1,47,'(b) Implement, validate activity, persist evidence, then clean',weight='bold')
    steps=[('DSP-free synthesize → place → route','Bounded clock-period search; setup / hold / pulse checks'),
           ('Post-route netlist + maximum-delay SDF','Replay known-state source-VCD inputs at achieved clock'),
           ('Gate VCD → SAIF → Vivado power','Validate coverage ≥95%; unknown physical-net time ≤0.1%'),
           ('Retain reports + physical maps; commit CSV','Delete transient workspace; release worker slot')]
    for i,(a,b) in enumerate(steps):
        y=34-i*11
        box(ax,8,y,84,9,a+'\n'+b,size=8.5)
        if i<3: arrow(ax,(50,y),(50,y-2))
    save(fig,'fpga_measurement_flow')


if __name__=='__main__':
    variants();region_map();selected();fixed_lane();fpga_flow()
    print(f'Wrote SVG/PDF/300-dpi PNG architecture figures to {OUT}')

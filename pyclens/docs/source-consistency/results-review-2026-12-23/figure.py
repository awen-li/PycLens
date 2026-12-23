"""Rebuild the print figure from Tables 11 and 12 of main-tosem(1).pdf."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

out=Path(__file__).resolve().parent
data=[('Constant values and types',17715,11844),('Bytecode instructions',17325,10782),
      ('Names and variable bindings',17212,10782),('Jump destinations',14000,8833),
      ('Code signatures and flags',11267,7148),('Required stack size',11260,7337),('Exception handling',9865,7040)]
den=(21864,13980)
assert sum(row[1] for row in data)==98644 and sum(row[2] for row in data)==63766
with (out/'Figure3_Data.csv').open('w',newline='') as f:
    w=csv.writer(f)
    w.writerow(['property','same_differences','same_total','same_percent','other_differences','other_total','other_percent'])
    for label,x,y in data:w.writerow([label,x,den[0],round(x*100/den[0],4),y,den[1],round(y*100/den[1],4)])
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8.6,'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none'})
ink='#1C2C38'
colors=['#1A537F','#A44418']
fig=plt.figure(figsize=(7.2,2.72),facecolor='white')
ax=fig.add_axes([.248,.155,.407,.719])
ax.set_xlim(0,100)
ax.set_ylim(-.5,6.5)
ax.set_axisbelow(True)
ax.set_yticks(range(7),[row[0] for row in data[::-1]])
ax.set_xticks(range(0,101,20))
ax.xaxis.set_major_formatter(PercentFormatter(decimals=0))
ax.tick_params(axis='both',colors=ink,length=0,pad=5)
ax.tick_params(axis='x',labelsize=8.1)
ax.grid(axis='x',color='#D1DAE1',linewidth=.5)
for s in ax.spines.values():s.set_visible(False)
for x,head in [(0,'Files with this difference'),(1.212,'Same archive'),(1.632,'Other archive')]:
    ax.text(x,1.06,head,transform=ax.transAxes,ha='left' if x==0 else 'center',va='bottom',color=ink,fontsize=8.55,fontweight='bold')
for j in range(2):
    ax.plot([1.035 if j==0 else 1.452],[1.093],transform=ax.transAxes,clip_on=False,
            marker='o' if j==0 else 's',markersize=4.3,markeredgewidth=0,color=colors[j])
for i,(k,x,y) in enumerate(data[::-1]):
    if i%2==0:
        ax.add_patch(plt.Rectangle((-.60,i-.47),2.43,.94,zorder=-2,color='#F1F5F7',transform=ax.get_yaxis_transform(),clip_on=False))
    for j,n in enumerate((x,y)):
        v=100*n/den[j]
        h=i+.142*(1-2*j)
        ax.hlines(h,0,v,colors=colors[j],lw=1.18)
        ax.plot([v],[h],color=colors[j],marker='o' if j==0 else 's',markersize=4,markeredgewidth=.2)
        ax.text([1.37,1.795][j],i,f'{n:,} ({v:.1f}%)',ha='right',va='center',color=ink,transform=ax.get_yaxis_transform(),fontsize=8.55)
fig.savefig(out/'Figure3.pdf',bbox_inches='tight',pad_inches=.045)
fig.savefig(out/'Figure3.png',bbox_inches='tight',pad_inches=.045,dpi=230)

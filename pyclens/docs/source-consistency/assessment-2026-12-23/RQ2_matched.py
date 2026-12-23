"""Plot Table 13 from the 25-page main-tosem(3).pdf and verify the printed aggregates."""
from pathlib import Path
import csv
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import matplotlib.ticker as tick

# Counts in order: original flag, observed complete, observed partial, no change complete, unresolved
props=['Instructions','Constants','Names and bindings','Jump targets','Stack size','Signatures','Exception handling']
groups=[
 ('Same archive',21864,[
 (17325,10055,9241,767,1801),(17715,9317,8379,2710,1458),(17212,9409,7645,2618,2192),
 (14000,5406,5966,6621,3871),(11260,3860,4201,8167,5636),(11267,3661,3951,8366,5886),(9865,1942,2850,10085,6987)]),
 ('Other archive',13980,[
 (10782,6069,6148,492,1271),(11844,5841,5988,1388,763),(10782,5326,5322,1903,1429),
 (8833,2743,4006,4486,2745),(7337,1936,2910,5293,3841),(7148,1634,2634,5595,4117),(7040,1198,2044,6031,4707)])]
here=Path(__file__).resolve().parent
with (here/'Table13_checked.csv').open('w', newline='') as stream:
    c=csv.writer(stream)
    c.writerow('source property differing_pairs positional_flag change_complete change_partial agreement_complete unresolved change_total pct_change_observed pct_unresolved'.split())
    for origin,n,rows in groups:
        for prop,row in zip(props,rows):
            p,x,y,z,u=row
            assert x+y+z+u==n
            c.writerow([origin,prop,n,*row,x+y,round(100*(x+y)/n,4),round(100*u/n,4)])
assert 12528+230+35==12793 and 6902+187+30==7119
assert 608+1083+134+202+332+674==3033
assert 183908+113979==297887
assert 199820+122411-200053==113766+8412
assert 162044+99999-99816==162227
assert 183908+113979-113766==184121
with (here/'Instruction_transitions.csv').open('w', newline='') as stream:
    c=csv.writer(stream)
    c.writerow('origin instruction_flag change_observed complete_agreement unresolved total'.split())
    for (origin,n,rows),new in zip(groups,[2903,2136]):
        p,x,y,z,u=rows[0]
        old_change=x+y-new
        old_agree=19
        old_unresolved=p-old_change-old_agree
        assert min(old_change,old_unresolved,u-old_unresolved,z-old_agree)>=0
        c.writerow([origin,'yes',old_change,old_agree,old_unresolved,p])
        c.writerow([origin,'no',new,z-old_agree,u-old_unresolved,n-p])
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':9,'pdf.fonttype':42,'svg.fonttype':'none','hatch.linewidth':0.55})
ink='#192e3d'
fig,axs=plt.subplots(1,2,figsize=(7.4,3.16),sharey=True)
fig.subplots_adjust(left=.187,right=.93,top=.87,bottom=.284,wspace=.30)
colors=['#114B70','#387C9C','#DFE6EA','#F3CC8B']
labels=['Change observed, complete matching','Change observed, partial matching','No change, complete matching','Unresolved']
hatches=['','////','','....']
edges=['none','#A3D1DF','none','#95622C']
for idx,(ax,(origin,n,rows)) in enumerate(zip(axs,groups)):
    ax.set_title(origin+f'   ($n$ = {n:,})',color=ink,weight='bold',fontsize=9.6, pad=6)
    for i,row in enumerate(rows):
        left=0
        for j,amount in enumerate(row[1:]):
            width=amount/n*100
            ax.barh(6-i,width,left=left,height=.72,color=colors[j],edgecolor=edges[j],linewidth=0,hatch=hatches[j])
            left+=width
        a=100*(row[1]+row[2])/n
        ax.text(102,6-i,f'{a:.1f}%',ha='left',va='center',size=8.1,weight='bold',color=colors[0])
    ax.set_yticks(range(7),props[::-1]); ax.set_ylim(-.53,6.53); ax.set_xlim(0,100)
    ax.xaxis.set_major_locator(tick.MultipleLocator(25))
    ax.xaxis.set_major_formatter(tick.PercentFormatter(decimals=0))
    ax.tick_params(axis='both',length=0,pad=3,colors=ink)
    ax.tick_params(axis='x',labelsize=8)
    for sp in ax.spines.values():sp.set_visible(False)
handles=[Patch(facecolor=c,hatch=h,edgecolor=e,linewidth=0,label=l) for c,h,e,l in zip(colors,hatches,edges,labels)]
fig.legend(handles=handles,loc='lower center',ncol=2,frameon=False,columnspacing=2,handlelength=1.7,
           handleheight=1,handletextpad=.6,fontsize=8.7,labelcolor=ink,bbox_to_anchor=(.5,.004))
for fmt in ['pdf','png']:
    fig.savefig(here/('PycLens_RQ2_Matched.'+fmt),bbox_inches='tight',dpi=240,pad_inches=.04)

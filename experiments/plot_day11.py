"""Reproduce DAY 11 figures from frozen DAY 7–10 CSVs; no benchmarks run."""
import argparse, json, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap

ALG=['naive','kmp','boyer_moore_both']; LAB=['Naive','KMP','BM Both']
COL=plt.rcParams['axes.prop_cycle'].by_key()['color'][:3]
REP=['repeated_full_match','repeated_last_character_mismatch','periodic']; RL=['Full match','Last mismatch','AB periodic']
plt.rcParams.update({'font.size':10,'axes.titlesize':11,'axes.labelsize':10,'figure.dpi':130,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.alpha':.18,'svg.fonttype':'none'})
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--output',type=Path);args=p.parse_args();root=args.root;out=args.output or root/'figures/day11';out.mkdir(parents=True,exist_ok=True)
sources={}; manifest=[]
def path(pattern):
    matches=list(root.glob('results/'+pattern));assert len(matches)==1,(pattern,matches);return matches[0]
def read(pattern):
    f=path(pattern);sources[str(f.relative_to(root))]=hashlib.sha256(f.read_bytes()).hexdigest();return pd.read_csv(f)
def js(pattern):
    f=path(pattern);sources[str(f.relative_to(root))]=hashlib.sha256(f.read_bytes()).hexdigest();return json.loads(f.read_text())
def save(fig,name,caption):
    fig.tight_layout();fig.savefig(out/(name+'.png'),dpi=300,bbox_inches='tight');fig.savefig(out/(name+'.svg'),bbox_inches='tight');plt.close(fig);manifest.append({'figure':name,'caption':caption})
def bars(ax,df,group,groups,value,labels=None,log=False):
    x=np.arange(len(groups));w=.24
    for i,a in enumerate(ALG):
        v=df[df.algorithm==a].set_index(group)[value].reindex(groups).to_numpy();ax.bar(x+(i-1)*w,v,w,label=LAB[i],color=COL[i])
    ax.set_xticks(x,labels or groups);ax.set_yscale('log' if log else 'linear');ax.legend(frameon=False,fontsize=8)
L='length_analysis_20261207T021305Z_7cad6766/';R='repetitive_analysis_20261208T015748Z_c05e471d/';D='day10_analysis/day10_analysis_20261210T020908Z_0229f840/';W='real_world_datasets/day9_real_world_datasets_20261209T004437Z_6e7795d8/'
assert js(D+'validation.json')['all_stage_data_valid']
l=read(L+'seed_aggregate.csv'); seeds=read(L+'seed_medians.csv'); rep=read(R+'repetitive_summary.csv'); theory=read(R+'theory_comparison.csv'); rules=read(R+'bm_rule_comparison.csv'); real=read(W+'summary.csv').merge(pd.DataFrame(js(W+'cases.json')),on='case_id',validate='many_to_one');alpha=read(D+'alphabet_aggregate.csv');pre=read(D+'preprocessing_analysis.csv');mem=read(D+'memory_ranges.csv');reuse=read(D+'reuse_actual_analysis.csv');be=read(D+'break_even_analysis.csv');win=read(D+'alphabet_winners.csv');selection=read(L+'selection_map.csv')
assert len(l)==96 and len(rep)==126 and len(alpha)==138 and len(win)==46 and len(real)==324 and (theory.difference==0).all()
# 1: length scaling with between-seed ranges (not within-run IQR)
fig,axs=plt.subplots(1,2,figsize=(9,3.5),sharey=True)
for ax,present in zip(axs,[True,False]):
 for a,label,c in zip(ALG,LAB,COL):
  q=l[(l.pattern_length==50)&(l.pattern_present==present)&(l.algorithm==a)].sort_values('text_length');s=seeds[(seeds.pattern_length==50)&(seeds.pattern_present==present)&(seeds.algorithm==a)].groupby('text_length').end_to_end_ns_median.agg(['min','max']).reindex(q.text_length);ax.plot(q.text_length,q.end_to_end_ns_seed_median_median/1e6,'o-',label=label,color=c);ax.fill_between(q.text_length.to_numpy(),s['min'].to_numpy()/1e6,s['max'].to_numpy()/1e6,alpha=.13,color=c)
 ax.set(xscale='log',yscale='log',xlabel='Text length n',title='Present' if present else 'Absent (same alphabet)');ax.legend(frameon=False)
axs[0].set_ylabel('End-to-end time (ms)');fig.suptitle('Uniform random text | alphabet 26, m = 50');save(fig,'01_length_scaling','DAY 7: median of 3 seed medians; shaded min–max of seed medians, not IQR.')
# 2
fig,axs=plt.subplots(1,2,figsize=(9,3.5),sharey=True)
for ax,present in zip(axs,[True,False]):
 for a,label,c in zip(ALG,LAB,COL):
  q=l[(l.text_length==1000000)&(l.pattern_present==present)&(l.algorithm==a)].sort_values('pattern_length');ax.plot(q.pattern_length,q.search_ns_paired_speedup_median,'o-',label=label,color=c)
 ax.axhline(1,color='gray',ls=':');ax.set(xscale='log',xlabel='Pattern length m',title='Present' if present else 'Absent');ax.legend(frameon=False)
axs[0].set_ylabel('Paired search speedup vs Naive (×)');fig.suptitle('Uniform random text | n = 1,000,000, alphabet 26');save(fig,'02_pattern_speedup','DAY 7: median of per-seed Naive / algorithm search-time ratios.')
# 3
fig,ax=plt.subplots(figsize=(7.5,3.7));q=rep.query('text_length==10000 and pattern_length==50').copy();q['ms']=q.search_median_ns/1e6;bars(ax,q,'input_type',REP,'ms',RL,True);ax.set(ylabel='Search time (ms, log scale)',title='Repetitive text | n = 10,000, m = 50');save(fig,'03_repetitive_runtime','DAY 8: search-only median of 20 repeats; three deterministic inputs.')
# 4
fig,ax=plt.subplots(figsize=(6,4));
for a,label,c in zip(ALG,LAB,COL):
 q=theory[theory.algorithm==a];ax.scatter(q.theoretical_search_comparisons,q.measured_search_comparisons,s=24,alpha=.65,label=label,color=c)
lo=theory.theoretical_search_comparisons.min();hi=theory.theoretical_search_comparisons.max();ax.plot([lo,hi],[lo,hi],':',color='black',label='Exact agreement');ax.set(xscale='log',yscale='log',xlabel='Theoretical comparisons',ylabel='Measured comparisons',title='All 126 repetitive-input results: exact agreement');ax.legend(frameon=False);save(fig,'04_theory_validation','DAY 8: all 126 measured algorithm/input rows agree exactly; coincident points overlap.')
# 5
fig,axs=plt.subplots(1,2,figsize=(9,3.6));modes=['bad_character_only','good_suffix_only','both'];q=rules[(rules.pattern_length==50)&(rules.input_type=='periodic')];assert len(q)==6
for ax,metric,label in zip(axs,['search_comparisons','average_shift_distance'],['Character comparisons','Mean shift distance']):
 for i,e in enumerate(['default','controlled']):
  v=q[q.experiment_mode==e].set_index('mode')[metric].reindex(modes);ax.bar(np.arange(3)+(i-.5)*.34,v,.34,label=e.capitalize())
 ax.set_xticks(range(3),['BC','GS','Both']);ax.set_ylabel(label);ax.set_ylim(0,ax.get_ylim()[1]*1.17);ax.legend(frameon=False,loc='upper center',ncol=2,fontsize=8)
fig.suptitle('BM rule ablation | AB periodic, n = 10,000, m = 50');save(fig,'05_bm_ablation','DAY 8: controlled match shift = 1 for all rules; default match shift differs. Both tables are built in every mode.')
# 6
fig,axs=plt.subplots(1,2,figsize=(9,3.7),sharey=True);types=['gutenberg_english','random_dna','periodic_dna']
for ax,present in zip(axs,[True,False]):
 q=real[(real.text_length==100000)&(real.pattern_length==100)&(real.requested_pattern_present==present)&(real.timing_type=='end_to_end_ns')].copy();q['ms']=q['median']/1e6;bars(ax,q,'input_type',types,'ms',['English','Random DNA','Periodic DNA'],True)
 for i,a in enumerate(ALG):
  z=q[q.algorithm==a].set_index('input_type').reindex(types);y=z['median'].to_numpy()/1e6;ax.errorbar(np.arange(3)+(i-1)*.24,y,yerr=np.array([y-z.q1.to_numpy()/1e6,z.q3.to_numpy()/1e6-y]),fmt='none',ecolor='black',capsize=2,lw=.7)
 ax.set_title('Present' if present else 'Absent')
axs[0].set_ylabel('End-to-end time (ms, log scale)');fig.suptitle('Real English and simulated DNA | n = 100,000, m = 100');save(fig,'06_real_dna','DAY 9: median and within-input Q1–Q3 of 20 repeats; one input seed, distributions and match counts differ.')
# 7
fig,axs=plt.subplots(1,2,figsize=(9,3.5));
for present in [True,False]:
 q=alpha[(alpha.n==10000)&(alpha.m==50)&(alpha.algorithm==ALG[2])&(alpha.pattern_present==present)].sort_values('alphabet_size');label='Present' if present else 'Absent';axs[0].plot(q.alphabet_size,q.bm_average_shift_distance_median,'o-',label=label);axs[1].plot(q.alphabet_size,q.end_to_end_ratio_of_aggregate_medians_vs_naive,'o-',label=label)
for ax,y in zip(axs,['Mean BM shift (characters)','End-to-end speedup (×)']):ax.set(xscale='log',xticks=[2,4,26,128],xlabel='Configured alphabet size',ylabel=y);ax.set_xticklabels(['2','4','26','128']);ax.legend(frameon=False)
fig.suptitle('Alphabet control | n = 10,000, m = 50');save(fig,'07_alphabet_effect','DAY 10: median of seed medians for shifts; speedup is ratio of aggregate time medians, not paired speedup.')
# 8
fig,ax=plt.subplots(figsize=(6.5,3.8));
for a,label,c in zip(ALG[1:],LAB[1:],COL[1:]):
 q=pre[(pre.pattern_type=='uniform_random')&(pre.configured_alphabet_size==26)&(pre.algorithm==a)].sort_values('pattern_length');ax.plot(q.pattern_length,q.preprocessing_ns_median/1000,'o-',label=label,color=c)
ax.set(xscale='log',yscale='log',xlabel='Pattern length m',ylabel='Preprocessing time (µs/call)',title='Preprocessing | uniform random, alphabet 26');ax.legend(frameon=False);ax.text(.02,.95,'Naive: no preprocessing (structural zero)',transform=ax.transAxes,va='top',fontsize=8);save(fig,'08_preprocessing','DAY 10: per-call time from batched samples; median of 3 seed medians; zero excluded from log axis.')
# 9
fig,ax=plt.subplots(figsize=(7,3.8));q=mem[(mem.phase=='preprocessed_search')&(mem.metric=='peak_additional_bytes')].copy();groups=['random_present_n100000_m100','repeated_full_match_n100000_m100'];q=q[q.case_id.isin(groups)];q['KiB']=q.median_bytes/1024;bars(ax,q,'case_id',groups,'KiB',['Random present','Repeated full match'],True);ax.set(ylabel='Additional peak (KiB, log scale)',title='Prepared search: Python allocations | n = 100,000, m = 100');save(fig,'09_memory','DAY 10: median of 5 tracemalloc trials; input and prepared tables excluded; output included, not RSS.')
# 10
fig,ax=plt.subplots(figsize=(7,3.8));
for a,label,c in zip(ALG[1:],LAB[1:],COL[1:]):
 q=reuse[reuse.algorithm==a].groupby('search_count').reuse_saving_vs_each_percent.agg(['median','min','max','count']);ax.plot(q.index,q['median'],'o-',label=label,color=c);ax.fill_between(q.index.to_numpy(),q['min'].to_numpy(),q['max'].to_numpy(),alpha=.13,color=c)
ax.axhline(0,color='gray',ls=':');ax.set(xscale='log',xticks=[1,10,100],xlabel='Searches per batch R',ylabel='Reuse saving vs rebuild (%)',title='Reuse savings across completed input groups');ax.set_xticklabels(['1 (24 groups)','10 (21 groups)','100 (18 groups)']);ax.legend(frameon=False);save(fig,'10_reuse_savings','DAY 10: median and min–max across completed input groups; changing group mix prevents clean across-R causal comparison.')
# 11
fig,ax=plt.subplots(figsize=(7,3.8));case='random26_absent_n10000_m100_s42';q=be[be.case_id==case];assert len(q)==2
for _,r in q.iterrows():
 a=r.algorithm;i=ALG.index(a);v=pd.DataFrame(json.loads(r.actual_model_comparisons));ax.plot(v.r,v.actual_reuse_ns/1e6,'o-',color=COL[i],label=LAB[i]+' actual');ax.plot(v.r,v.model_reuse_ns/1e6,'--',color=COL[i],label=LAB[i]+' model')
q2=reuse[(reuse.algorithm=='kmp')&reuse.case_id.str.startswith(case+'_R')].sort_values('search_count');ax.plot(q2.search_count,q2.naive_total_median_ns/1e6,'o-',color=COL[0],label='Naive actual');ax.set(xscale='log',yscale='log',xlabel='Searches per batch R',ylabel='Batch time (ms)',title='Cost model vs actual | random alphabet 26, absent, n=10k, m=100');ax.legend(frameon=False,ncol=2,fontsize=8);save(fig,'11_break_even','DAY 10: actual batch medians vs P+R×S_A model. KMP no finite break-even; BM estimated minimum R=1 for this input.')
# 12
fig,axs=plt.subplots(2,2,figsize=(8,6));cmap=ListedColormap(COL+['#dddddd']);
for ax,(n,pres) in zip(axs.flat,[(10000,True),(10000,False),(100000,True),(100000,False)]):
 mat=np.full((4,3),3);labels=np.full((4,3),'N/A',dtype=object)
 for i,al in enumerate([2,4,26,128]):
  for j,m in enumerate([10,50,100]):
   q=win[(win.n==n)&(win.pattern_present==pres)&(win.alphabet_size==al)&(win.m==m)];
   if q.empty:continue
   r=q.iloc[0];a=ALG.index(r.fastest_algorithm);mat[i,j]=a;unc=r.winner_margin_percent<=5 or len({s.split(':')[1] for s in r.seed_winners.split(';')})>1;labels[i,j]=['N','K','BM'][a]+('*' if unc else '')
 ax.imshow(mat,cmap=cmap,vmin=0,vmax=3,aspect='auto');ax.grid(False);ax.set_xticks(range(3),[10,50,100]);ax.set_yticks(range(4),[2,4,26,128]);ax.set(xlabel='Pattern length m',ylabel='Alphabet size',title=f'n={n:,} | '+('Present' if pres else 'Absent'))
 for i in range(4):
  for j in range(3):ax.text(j,i,labels[i,j],ha='center',va='center',color='black' if mat[i,j]==3 else 'white',weight='bold')
fig.suptitle('Measured end-to-end winner | N=Naive, K=KMP, BM=Boyer–Moore\n* margin ≤5% or seed disagreement; N/A = impossible absence',fontsize=11);save(fig,'12_selection_map','DAY 10: 46 seed-aggregate conditions; exploratory flags, not statistical significance. Missing 2 aggregate cells represent 6 impossible input seeds.')
(out/'manifest.json').write_text(json.dumps({'figures':manifest,'source_sha256':sources},indent=2),encoding='utf-8')
print(f'Created {len(manifest)} figures in PNG and SVG; {len(sources)} source files hashed.')

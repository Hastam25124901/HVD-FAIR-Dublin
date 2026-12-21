import pandas as pd, numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':'serif','font.size':7})
codes=['F1','F2','F3','F4','A1','A2','I1','I2','I3','R1.1','R1.2','R1.3','HVD1','HVD2','HVD3']
rows={'DCC air pollution':[1,2,2,2,2,0,0,1,0,1,1,0,2,1,0],
'EPA AQ data (HVD)':[1,1,2,2,2,0,0,1,0,1,1,2,2,1,0],
'EPA AQ stations (HVD)':[1,1,2,2,2,0,0,1,0,1,1,2,2,1,0],
'NTA GTFS (HVD)':[1,1,2,2,1,0,0,1,0,1,1,2,2,2,2],
'Tailte SA 2022':[1,2,2,2,1,0,0,0,0,0,2,2,0,2,0]}
M=np.array(list(rows.values()))
from matplotlib.colors import ListedColormap
cm=ListedColormap(['#c8553d','#f2d0a4','#4f9d69'])
fig,ax=plt.subplots(figsize=(6.4,1.9))
ax.imshow(M,cmap=cm,vmin=0,vmax=2,aspect='auto')
for i in range(M.shape[0]):
    for j in range(M.shape[1]): ax.text(j,i,M[i,j],ha='center',va='center',fontsize=8)
ax.set_xticks(range(15)); ax.set_xticklabels(codes,fontsize=6.8)
ax.set_yticks(range(5)); ax.set_yticklabels(rows.keys(),fontsize=7.5)
ax.set_xticks(np.arange(-.5,15,1),minor=True); ax.set_yticks(np.arange(-.5,5,1),minor=True)
ax.grid(which='minor',color='white',lw=1); ax.tick_params(which='minor',length=0)
for x in [3.5,5.5,8.5,11.5]: ax.axvline(x,color='k',lw=0.8)
fig.tight_layout(pad=0.2); fig.savefig('fig_heatmap.pdf')
d=pd.read_csv('station_coverage.csv')
fig,axs=plt.subplots(1,2,figsize=(3.45,1.7),sharex=True)
for ax,p,lab in [(axs[0],'NO2','NO$_2$'),(axs[1],'PM2.5','PM$_{2.5}$')]:
    x=d[[p,'dep800','eoi']].dropna()
    ax.scatter(x.dep800,x[p],s=10,c='#2b6cb0',edgecolor='k',lw=0.3)
    ax.set_xscale('log'); ax.set_xlabel('Departures within 800 m (Wed)')
    ax.set_ylabel(lab+r' 2024 mean ($\mu$g/m$^3$)')
    ax.grid(alpha=.3,lw=.4)
axs[0].axhline(40,ls='--',color='#c8553d',lw=.7); axs[0].text(130,38.5,'current limit',fontsize=5.5,color='#c8553d',va='top')
axs[0].axhline(20,ls=':',color='#c8553d',lw=.7); axs[0].text(130,19,'2030 limit',fontsize=5.5,color='#c8553d',va='top')
axs[1].axhline(10,ls=':',color='#c8553d',lw=.7); axs[1].text(130,9.8,'2030 limit',fontsize=5.5,color='#c8553d',va='top')
fig.tight_layout(pad=0.3); fig.savefig('fig_scatter.pdf')
print('ok')
names=['NTA GTFS','EPA AQ data','EPA AQ stations','DCC air poll.','Tailte SA']
grp={'F':[6,6,6,7,7],'A':[1,2,2,2,1],'I':[1,1,1,1,0],'R':[4,4,4,2,4],'HVD':[6,3,3,3,2]}
mqa=[70.0,63.3,63.3,66.7,66.7]
cols={'F':'#2b6cb0','A':'#63b3ed','I':'#9ae6b4','R':'#38a169','HVD':'#dd6b20'}
fig,ax=plt.subplots(figsize=(3.45,1.75))
y=np.arange(5); left=np.zeros(5)
for g,v in grp.items():
    v=np.array(v)/30*100; ax.barh(y,v,left=left,color=cols[g],label=g,height=.6,edgecolor='white',lw=.4); left+=v
ax.scatter(mqa,y,marker='D',color='k',s=12,zorder=3,label='MQA')
ax.set_yticks(y); ax.set_yticklabels(names); ax.invert_yaxis(); ax.set_xlim(0,100); ax.set_xlabel('Score (%)')
ax.legend(ncol=6,fontsize=5.5,loc='lower center',bbox_to_anchor=(.45,1.0),frameon=False,handlelength=1,columnspacing=.8)
ax.grid(axis='x',alpha=.3,lw=.4)
fig.tight_layout(pad=0.3); fig.savefig('fig_compare.pdf')

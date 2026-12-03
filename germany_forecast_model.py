"""Germany 2036: believing / belonging / practice, West and East separately, then Germany total.
Data: WVS Time Series 1981-2022, Germany, waves 1997, 2006, 2013, 2018 (Berlin excluded; West 84% / East 16% fixed).
Selected model (chosen by back-cast, see model_comparison.csv): logit(p) = b0 + b1*cohort   (cohort = (birth-1960)/10)
i.e. "cohort replacement": each generation keeps its level, the population changes because generations replace each other."""
import numpy as np, pandas as pd
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
rng=np.random.default_rng(2036)
OUT='/mnt/user-data/outputs/'
cols=['COUNTRY_ALPHA','S020','S017','X048ISO','X002','F063','F025','F028']
d=pd.read_stata('/mnt/user-data/uploads/Trends_VS_1981_2022_Stata_v4_1.dta',columns=cols,convert_categoricals=False)
d=d[(d.COUNTRY_ALPHA=='DEU')&(d.X002>0)].copy()
east={276004,276008,276013,276014,276016}
d['reg']=np.where(d.X048ISO==276003,'Berlin',np.where(d.X048ISO.isin(east),'East','West'))
d=d[d.reg!='Berlin'].copy(); d['year']=d.S020
d['believe']=np.where(d.F063>0,(d.F063>=6)*1.0,np.nan)      # God important (6-10)
d['belong']=np.where(d.F025>=0,(d.F025>=1)*1.0,np.nan)      # belongs to a denomination
d['practice']=np.where(d.F028>0,(d.F028<=3)*1.0,np.nan)     # services at least monthly
d['cx']=(d.X002-1960)/10; d['px']=(d.year-2006)/10
d['w']=d.S017/d.groupby(['reg','year']).S017.transform('mean')
DIMS=['believe','belong','practice']; WW,WE=0.84,0.16; NB=500
YEARS=[1997,2006,2013,2018]

def fit(X,y,w):
    b=np.zeros(X.shape[1])
    for _ in range(50):
        eta=X@b; p=1/(1+np.exp(-eta)); s=w*p*(1-p)+1e-12; z=eta+(y-p)/np.maximum(p*(1-p),1e-12)
        XtW=X.T*s; bn=np.linalg.solve(XtW@X+1e-8*np.eye(X.shape[1]),XtW@z)
        if np.max(abs(bn-b))<1e-8: b=bn;break
        b=bn
    return b
def X(cx,px,kind): return np.column_stack([np.ones(len(cx)),cx]+([px] if kind=='full' else []))
def fitk(g,v,kind='cohort'):
    m=g[v].notna(); return fit(X(g.cx[m].values,g.px[m].values,kind),g[v][m].values,g.w[m].values)
def predk(b,cx,px,kind='cohort',shift=0.0):
    return 1/(1+np.exp(-(X(cx,px,kind)@b+shift)))
def wmean(g,v):
    m=g[v].notna(); return 100*np.average(g.loc[m,v],weights=g.loc[m,'w'])
def boot(g):
    return g.groupby('year',group_keys=False).apply(lambda x:x.sample(len(x),replace=True,random_state=int(rng.integers(1e9))))

# ===== 1. model selection by back-cast (two targets) =====
rows=[]
for target,train in [(2013,[1997,2006]),(2018,[1997,2006,2013])]:
    for reg in ['West','East']:
        for v in DIMS:
            gtr=d[(d.reg==reg)&d.year.isin(train)]; gt=d[(d.reg==reg)&(d.year==target)&d[v].notna()]
            r=dict(target=target,region=reg,dim=v,observed=wmean(gt,v),naive_last_wave=wmean(d[(d.reg==reg)&(d.year==train[-1])],v))
            for kind in ['full','cohort']:
                b=fitk(gtr,v,kind); r[kind]=100*np.average(predk(b,gt.cx.values,np.full(len(gt),(target-2006)/10),kind),weights=gt.w)
            rows.append(r)
MC=pd.DataFrame(rows)
for k in ['naive_last_wave','full','cohort']: MC['err_'+k]=MC[k]-MC.observed
MC.round(1).to_csv(OUT+'germany_model_comparison.csv',index=False)
print(MC.groupby('target')[['err_naive_last_wave','err_full','err_cohort']].apply(lambda x:x.abs().mean()).round(2))
RMSE=float(np.sqrt((MC.err_cohort**2).mean())); print('pooled back-cast RMSE of chosen model:',round(RMSE,2),'pp')

# ===== 2. scenarios =====
# high  = "stabilisation": cohorts born after 1999 stay at the level of the 1999 cohort, no period change
# central = cohort replacement only (validated model)
# low   = "acceleration": additionally -0.15 logit per decade since the last wave (judgement; about the size of the West period slope of belonging in the full model)
DELTA=-0.15
def scen_forecast(b,birth,wt,years_ahead,scen):
    cb=np.minimum(birth,1999) if scen=='high' else birth
    shift=DELTA*years_ahead/10 if scen=='low' else 0.0
    return 100*np.average(predk(b,(cb-1960)/10,None,'cohort',shift),weights=wt)
SC=['high','central','low']

# ===== 3. adult population in 2036 =====
def surv(a): A,B=2.5e-5,0.095; return np.exp(-(A/B)*(np.exp(B*a)-np.exp(B*18)))
def pop2036(reg):
    g=d[(d.reg==reg)&(d.year==2018)]; a18=2018-g.X002.values
    w=g.w.values*surv(a18+18)/surv(a18)
    ref=g[(g.X002>=1990)&(g.X002<=2000)]; per=ref.w.sum()/11; eb=np.arange(2001,2019)
    return np.concatenate([g.X002.values,eb]),np.concatenate([w,np.full(len(eb),per)])

# ===== 4. forecast to 2036 =====
res=[];BS={}
for reg in ['West','East']:
    birth,wt=pop2036(reg); g=d[d.reg==reg]
    for v in DIMS:
        b0=fitk(g,v); pt={s:scen_forecast(b0,birth,wt,18,s) for s in SC}
        bs={s:[] for s in SC}
        for _ in range(NB):
            bb=fitk(boot(g),v)
            for s in SC: bs[s].append(scen_forecast(bb,birth,wt,18,s))
        BS[(reg,v)]={s:np.array(bs[s]) for s in SC}
        res.append(dict(region=reg,dim=v,obs_2018=wmean(g[g.year==2018],v),**{'scen_'+s:pt[s] for s in SC},
                        boot_low=min(np.percentile(bs[s],5) for s in SC),boot_high=max(np.percentile(bs[s],95) for s in SC)))
for v in DIMS:
    pt={s:WW*[r for r in res if r['region']=='West' and r['dim']==v][0]['scen_'+s]+WE*[r for r in res if r['region']=='East' and r['dim']==v][0]['scen_'+s] for s in SC}
    comb={s:WW*BS[('West',v)][s]+WE*BS[('East',v)][s] for s in SC}
    res.append(dict(region='Germany',dim=v,obs_2018=WW*wmean(d[(d.reg=='West')&(d.year==2018)],v)+WE*wmean(d[(d.reg=='East')&(d.year==2018)],v),
                    **{'scen_'+s:pt[s] for s in SC},boot_low=min(np.percentile(comb[s],5) for s in SC),boot_high=max(np.percentile(comb[s],95) for s in SC)))
FC=pd.DataFrame(res)
FC['min_2036']=(FC[['scen_high','scen_central','scen_low','boot_low']].min(axis=1)-RMSE).clip(lower=0)
FC['max_2036']=(FC[['scen_high','scen_central','scen_low','boot_high']].max(axis=1)+RMSE).clip(upper=100)
FC['central_2036']=FC.scen_central
FC.round(1).to_csv(OUT+'germany_forecast_2036_final.csv',index=False)
pd.set_option('display.width',220)
print(FC[['region','dim','obs_2018','scen_low','central_2036','scen_high','boot_low','boot_high','min_2036','max_2036']].round(1).to_string())

# ===== 5. back-cast with exactly the same range procedure =====
bc=[]
for target,train in [(2013,[1997,2006]),(2018,[1997,2006,2013])]:
    ahead=target-train[-1]
    for reg in ['West','East']:
        for v in DIMS:
            gtr=d[(d.reg==reg)&d.year.isin(train)]; gt=d[(d.reg==reg)&(d.year==target)&d[v].notna()]
            b0=fitk(gtr,v); birth=gt.X002.values; wt=gt.w.values
            pt={s:scen_forecast(b0,birth,wt,ahead,s) for s in SC}
            ds={s:[] for s in SC}
            for _ in range(300):
                bb=fitk(boot(gtr),v)
                for s in SC: ds[s].append(scen_forecast(bb,birth,wt,ahead,s))
            lo=min(np.percentile(ds[s],5) for s in SC); hi=max(np.percentile(ds[s],95) for s in SC)
            obs=wmean(gt,v)
            bc.append(dict(target=target,region=reg,dim=v,observed=obs,predicted=pt['central'],error=pt['central']-obs,
                           range_no_allowance=f'{lo:.0f}-{hi:.0f}',in_range_no_allowance=lo<=obs<=hi,
                           min=max(lo-RMSE,0),max=min(hi+RMSE,100),in_range_with_allowance=(lo-RMSE)<=obs<=(hi+RMSE)))
BC=pd.DataFrame(bc); BC.round(1).to_csv(OUT+'germany_backcast_final.csv',index=False)
print(BC.round(1).to_string())
print('coverage without allowance:',BC.in_range_no_allowance.mean().round(2),' with allowance:',BC.in_range_with_allowance.mean().round(2))

# ===== 6. chart =====
fig,ax=plt.subplots(3,3,figsize=(13,10),sharex=True)
names={'believe':'Віра (Бог важливий, 6-10)','belong':'Належність (є конфесія)','practice':'Практика (≥1 раз/міс.)'}
for j,v in enumerate(DIMS):
    for i,reg in enumerate(['West','East','Germany']):
        a=ax[i][j]
        if reg=='Germany': obs=[WW*wmean(d[(d.reg=='West')&(d.year==y)],v)+WE*wmean(d[(d.reg=='East')&(d.year==y)],v) for y in YEARS]
        else: obs=[wmean(d[(d.reg==reg)&(d.year==y)],v) for y in YEARS]
        r=FC[(FC.region==reg)&(FC.dim==v)].iloc[0]
        a.plot(YEARS,obs,'o-',color='#1f4e79'); a.plot([2018,2036],[obs[-1],r.central_2036],'--',color='#1f4e79')
        a.errorbar([2036],[r.central_2036],yerr=[[r.central_2036-r.min_2036],[r.max_2036-r.central_2036]],fmt='s',color='#c0392b',capsize=5)
        a.set_ylim(0,100); a.grid(alpha=.3); a.set_title(f"{ {'West':'Захід','East':'Схід','Germany':'Німеччина'}[reg]}: {names[v]}",fontsize=9)
plt.tight_layout(); plt.savefig(OUT+'germany_forecast_2036.png',dpi=130)

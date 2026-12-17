"""Render aggregate scores only."""
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from dx_features import DEST, ATTRS

def main():
    data=json.loads((DEST/'results.json').read_text(encoding='utf8'))
    fig,(a,b)=plt.subplots(1,2,figsize=(12,7),gridspec_kw={'width_ratios':[1.4,1]})
    fig.subplots_adjust(left=.15,right=.94,top=.74,bottom=.24,wspace=.3)
    fig.text(.06,.91,'MingZheng   /   TongueDx2',fontsize=22,weight='bold',color='#153a51')
    fig.text(.06,.85,'01    Eight-attribute baseline     /     Frozen protocol     /     Segmented images',fontsize=12)
    test=data['strict']['test']
    a.set_title('Holdout AUROC after duplicate exclusion',loc='left',pad=14)
    for i,k in enumerate(ATTRS):
        v=test[k]['auc']
        a.barh(i,v,color='#167870',height=.55)
        a.text(v+.012,i,f'{v:.3f}',va='center')
    a.set_yticks(range(8),ATTRS)
    a.invert_yaxis()
    a.set_xlim(0,1.08)
    a.axvline(.5,color='#555',ls=':')
    b.set_title('Macro AUROC by split',loc='left',pad=14)
    for name,c in [('official','#be6325'),('strict','#167870')]:
        b.plot(range(1,7),[data[name][k]['macro']['auc'] for k in ['1','2','3','4','5','test']],marker='o',label=name,color=c)
    b.set_xticks(range(1,7),['1','2','3','4','5','Test'])
    b.set_ylim(.4,1)
    b.legend(frameon=False)
    for ax in (a,b):ax.spines[['top','right']].set_visible(False)
    fig.text(.06,.13,'Strict: all repeated original or segmented file hashes excluded. Subject independence is unverified.')
    fig.text(.06,.08,'Experimental scores may be inaccurate. Human review required. No clinical use.  /  Source: TongueDx, CC BY-NC-SA 4.0')
    fig.savefig(DEST/'figure.pdf')
    fig.savefig(DEST/'figure.png',dpi=180)

if __name__=='__main__':main()

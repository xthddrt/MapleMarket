def sp(F,loc=0.94):
    x=int(F*loc); n=len(str(x))-2
    if n<1: return max(1,x)
    s=10**n; return ((x+1)//s)*s-1
def pmax(F,A,k):
    v=min(0.75*F,(0.97*sp(F)-A)/(1+k))
    return v
fairs=[2000,5000,10000,20000,50000,100000,250000,500000,1000000]
def k(M,h): 
    h=min(max(h,3.4),12.7)
    return 0.242*(1e6/M)**0.6*(h/6.93)**0.6
for M in [5e5,1e6,2e6]:
  for h in [12.2,6.93,3.4]:
    kk=k(M,h); print(f"M={M/1e6}M h={h} k={kk:.3f}")
    for kind,A in [("scroll",2000),("NX",9000)]:
        row=[]
        for F in fairs:
            v=pmax(F,A,kk)
            if v<=0.01*F: row.append("never")
            else: row.append(f"{v/F:.2f}{'c' if v>=0.75*F-1e-9 else ''} ({int(v):,})")
        print(kind," | ".join(row))

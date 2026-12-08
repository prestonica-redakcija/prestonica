import numpy as np,wave,sys
RAD=sys.argv[1]; DUR_ARG=float(sys.argv[2]); PRELAZI=[float(x) for x in sys.argv[3].split(',') if x]
SR=44100; DUR=DUR_ARG; n=int(DUR*SR); t=np.arange(n)/SR
BPM=84; beat=60/BPM; bar=4*beat
def nf(m): return 440*2**((m-69)/12)
chords=[[53,57,60,64],[52,55,59,62],[50,53,57,60],[48,52,55,59]]  # Fmaj7 Em7 Dm7 Cmaj7
bass=[41,40,38,36]
out=np.zeros(n)
def put(st,sig,g=1):
    i=int(st*SR); L=min(len(sig),n-i)
    if L>0: out[i:i+L]+=g*sig[:L]
def ep(f,d,v):  # električni klavir
    tt=np.arange(int(d*SR))/SR; env=np.exp(-tt*2.2)*(1-np.exp(-tt*200))
    s=np.sin(2*np.pi*f*tt)+0.35*np.sin(2*np.pi*2*f*tt)*np.exp(-tt*4)+0.1*np.sin(2*np.pi*3*f*tt)*np.exp(-tt*7)
    return v*s*env*(1+0.06*np.sin(2*np.pi*4.5*tt))
def pad(fs,d,v):
    tt=np.arange(int(d*SR))/SR; env=np.minimum(1,tt/0.8)*np.minimum(1,(d-tt)/0.8)
    s=sum(np.sin(2*np.pi*f*tt)+0.5*np.sin(2*np.pi*f*1.003*tt) for f in fs)/len(fs)
    return v*s*env
k=0; st=0.0
while st<DUR:
    ch=chords[k%4]
    put(st,pad([nf(m) for m in ch],bar+0.5,0.10))
    put(st,ep(nf(bass[k%4]),bar,0.20))
    # arpeggio na osminama
    arp=[ch[0]+12,ch[2]+12,ch[1]+12,ch[3]+12,ch[2]+12,ch[1]+12,ch[3]+12,ch[2]+12]
    for j,m in enumerate(arp):
        put(st+j*beat/2,ep(nf(m),1.2,0.07 if j%2 else 0.09))
    for b in range(4):
        tt=np.arange(int(0.25*SR))/SR
        if b in (0,2): put(st+b*beat,0.35*np.sin(2*np.pi*(50+40*np.exp(-tt*30))*tt)*np.exp(-tt*14))
        sh=np.random.randn(int(0.06*SR)); sh=np.diff(sh,prepend=0)*np.exp(-np.arange(len(sh))/SR*60)
        put(st+b*beat+beat/2,0.025*sh)
    st+=bar; k+=1
# reverb
ir=np.random.randn(int(1.6*SR))*np.exp(-np.arange(int(1.6*SR))/SR*3.2)*0.02
wet=np.convolve(out,ir)[:n]
mix=out+wet*0.9
mix*=np.minimum(1,t/1.2)*np.minimum(1,(DUR-t)/1.5)
mix/=np.max(np.abs(mix)); mix*=0.9
w=wave.open(RAD+'/muzika.wav','w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix*32767).astype(np.int16).tobytes()); w.close()
# meki "vuš" na prelazima (bez dinga)
fx=np.zeros(n)
for s in PRELAZI:
    i=int((s-0.35)*SR); L=int(0.6*SR); nz=np.random.randn(L); nz=np.convolve(nz,np.ones(30)/30,'same')*np.hanning(L)*0.5
    fx[i:i+L]+=nz[:n-i]
fx/=np.max(np.abs(fx))*1.0; fx*=0.5
w=wave.open(RAD+'/fx.wav','w'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((fx*32767).astype(np.int16).tobytes()); w.close()


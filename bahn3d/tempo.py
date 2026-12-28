import szene as S, time, numpy as np, cv2, kamerabild as C, json
A=S.baue(); L=dict(C.K['lampen']); L.update({'Auto 1':3.,'Auto 2':3.,'Auto 5':9.,'Auto 6':16.}); S.setze_licht(L)
def reihe(name,n,**k):
    z=[]
    for i in range(n):
        for nr,s,q in ((1,.063,.05),(2,.755,-.05),(5,.496,-.05),(6,.769,.05)): S.stelle(A[nr],(s+.004*i)%1,q)
        t=time.time(); M=S.rendere(**k); z.append(time.time()-t)
    print('%-26s erstes %.1f s, danach %.2f s je Bild'%(name,z[0],np.median(z[1:])),flush=True); return M
S.bpy.context.scene.render.use_persistent_data=True
M=reihe('Cycles 480x360, 8 Proben',5,proben=8,massstab=.5); cv2.imwrite('bilder/schnell-cycles.png',C.zeige(M)); M=reihe('Cycles 960x720, 16 Proben',3,proben=16,massstab=1.); cv2.imwrite('bilder/schnell-960.png',C.zeige(M))
S.bpy.ops.wm.save_as_mainfile(filepath=S.H+'/bahn.blend',compress=True)
try:
    S.bpy.context.scene.eevee.taa_render_samples=8; M=reihe('Eevee 480x360',5,massstab=.5,motor='BLENDER_EEVEE'); cv2.imwrite('bilder/schnell-eevee.png',C.zeige(M))
except Exception as e: print('Eevee:',type(e).__name__,str(e)[:200])

import sys,os,json,subprocess,shutil
name,minutes=sys.argv[1],int(sys.argv[2]); d=f'/tmp/gd/run-{name}'; shutil.rmtree(d,ignore_errors=True); mod=d+'/mods/bot'; os.makedirs(mod)
json.dump({"name":"bot","version":"0.0.1","title":"t","author":"t","factorio_version":"2.1","dependencies":["base","space-age"]},open(mod+'/info.json','w'))
shutil.copy('/tmp/gd/bot.lua',mod+'/control.lua'); open(mod+'/plan.lua','w').write('return [==['+open(f'/tmp/gd/plan-{sys.argv[3]}.json').read()+']==]')
G='/tmp/fac/factorio'; open(d+'/config.ini','w').write(f'[path]\nread-data={G}/data\nwrite-data={d}\n')
x=[G+'/bin/x64/factorio','-c',d+'/config.ini','--mod-directory',d+'/mods']
r=subprocess.run(x+['--create',d+'/t.zip'],capture_output=True,text=True)
if r.returncode: print(r.stdout[-2500:]); sys.exit(1)
with open(d+'/out.txt','w') as o: subprocess.run(x+['--benchmark',d+'/t.zip','--benchmark-ticks',str(minutes*3600+1)],stdout=o,stderr=o)

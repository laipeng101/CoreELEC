"""Reconstruct approximate package durations from the completed three-slot builds."""
import csv, json, re, subprocess
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

out = Path('reports')
out.mkdir(exist_ok=True)
plan = {v['name']:v['wants'] for v in json.loads(Path('input/plan.json').read_text())}
source = json.loads(Path('input/lines.json').read_text())
jobs = {
    'SDK':153619145421, 'Host':153636436134, 'LLVM':153649829108,
    'Platform':153678552895, 'VSDB':153725167914, 'T5':153725167971,
    'Runtime':153722835193, 'Kodi':153770631543,
    'VSDB image':153791492683, 'T5 image':153791492450,
}
def seconds(s):
    return datetime.fromisoformat(s).timestamp()

opts = ['--allow-escape-sequences'] if b'--allow-escape-sequences' in subprocess.check_output(['gh','api','--help']) else []
def api(path):
    return subprocess.check_output(['gh','api','repos/laipeng101/CoreELEC/actions/'+path,*opts])

def trace(stage):
    raw = api('jobs/'+str(jobs[stage])+'/logs').decode(errors='replace')
    raw = re.sub(r'\x1b\[[0-9;]*[mK]', '', raw)
    built = {f'{p}:{t}' for p,t in re.findall(r'Z BUILD\s+(\S+) \((\w+)\)',raw)}
    order = sorted((int(n),k,seconds(t)) for t,k,n in re.findall(r'(\S+Z) <<< (\S+) seq (\d+) <<<', raw))
    done = sorted((int(n),k,seconds(t)) for t,n,k in re.findall(r'(\S+Z) \[(\d+)/\d+\] \[DONE\]\s+\w+\s+(\S+)', raw))
    assert len(order)==len(done)>0
    pending = {k for _,k,_ in order}
    result, active = {}, set()
    now = done[0][2]
    i = 0
    for _,key,end in done:
        while len(active)<3 and i<len(order):
            _,name,finish = order[i]
            if pending.intersection(plan[name]):
                break
            result[name] = (round(max(0,finish-now),2),name in built)
            i+=1
            active.add(name)
        active.remove(key)
        pending.remove(key)
        now = end
    assert not pending
    print(stage,len(result),sum(v[1] for v in result.values()))
    return stage,result

def write(name, header, rows):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(header)
        w.writerows(rows)

with ThreadPoolExecutor(3) as pool:
    durations = dict(pool.map(trace,jobs))
rows=[]
for n,job in jobs.items():
    for name,(elapsed,built) in durations[n].items():
        rows.append([name,n,elapsed,'BUILD' if built else '无 BUILD 标记',job])
write('all-stages.csv',['任务','阶段','估算占用秒数','构建标记','GitHub Job'],rows)
nodes={}
for stage in ('Host','SDK','LLVM','Platform','VSDB','Runtime','Kodi','VSDB image'):
    for k,(dt,built) in durations[stage].items():
        nodes.setdefault(k,[k.split(':')[0],k.split(':')[1],stage,dt,'BUILD' if built else '无 BUILD 标记',jobs[stage]])
assert set(nodes)==set(plan)
write('373-tasks.csv',['软件包','目标','首次出现阶段','估算秒数','构建标记','GitHub Job'], sorted(nodes.values(),key=lambda r:-r[3]))
times=[]
for run in [49852843905,49857951091,49867017977,49882329157]:
    for j in json.loads(api('runs/'+str(run)+'/jobs?per_page=100'))['jobs']:
        if j['conclusion']!='success':
            continue
        steps={s['name']:seconds(s['completed_at'])-seconds(s['started_at']) for s in j['steps'] if s['conclusion']=='success'}
        times.append([run,j['name'],j['id'],j['started_at'],j['completed_at'],int(seconds(j['completed_at'])-seconds(j['started_at'])),int(steps.get('Build and verify',0)),'复用' if 'Record checkpoint reuse' in steps else ''])
write('actions.csv',['运行 ID','作业','Job ID','开始 UTC','结束 UTC','作业实测秒','构建及校验实测秒','检查点'],times)
langs=['C','C Header','C++','C++ Header','Rust','Assembly']
counts={}
bylanguage=[]
for pkg,info in source['packages'].items():
    assert not info['errors']
    value=[0]*9
    for file,types in info['data'].items():
        for lang,(code,lines,comments,blanks,files) in types.items():
            assert lines==code+comments+blanks
            bylanguage.append([pkg,file,lang,code,lines,comments,blanks,files])
            if lang in langs:
                value[langs.index(lang)]+=code
                value[6]+=code
                value[7]+=lines
                value[8]+=files
    counts[pkg]=value
write('languages.csv',['来源','输入','scc 类别','非注释非空行','物理行','注释行','空行','文件数'],bylanguage)
totals=[sum(v[i] for k,v in counts.items() if k not in ('linux-stock','coreelec-tree')) for i in range(9)]
assert totals==[48497063,12646123,10838040,2763863,22066867,5188479,102000435,139307270,438361]
summary=[]
for name in sorted(set(counts)|{k.split(':')[0] for k in nodes}):
    tasks=[v for v in nodes.values() if v[0]==name]
    kind='对照，不计入' if name in ('linux-stock','coreelec-tree') else ('独立输入' if name in counts else '无独立输入')
    summary.append([name,kind,*counts.get(name,['']*9),', '.join(t[1] for t in tasks),round(sum(t[3] for t in tasks),2) if tasks else ''])
write('packages.csv',['包名','口径',*langs,'六类有效行','六类物理行','六类文件数','涉及目标','各目标首次占用秒数之和（估算）'],[ ['合计','VSDB 口径',*totals],*sorted(summary,key=lambda row:-(row[8] or 0)) ])
(out/'说明.txt').write_text("""CoreELEC P3i T5 · b731b91 · #28 双版本固件

packages.csv 每个独立输入计一次。linux 为 VSDB，linux-stock 仅作对照。coreelec-tree 是构建仓库，另列。
源码按 #24 输入和固定的两版内核统计。scc 4.1.0 计 C、C 头、C++、C++ 头、Rust、汇编。有效行剔除空行和纯注释行。包含上游完整目录中的测试、未启用平台、内嵌依赖和预生成代码。未跟踪单个编译器输入或构建中新下载的依赖。无独立输入可能共用其他包源码，也可能是打包任务。
languages.csv 含全部文件类型，文本数据和文档也在其中。不要将所有列直接视为可执行源码。
actions.csv 为四次运行的成功作业及 Build and verify 步骤实测。时间为 UTC。最后一次运行 ID 49882329157。
373-tasks.csv 以依赖图首次覆盖为准，Host 取 #20，SDK 其余目标取 #15，LLVM 取 #20，Platform 和驱动取 #24，运行库、Kodi 与封包取 #28。原版内核已在 Platform 构建，VSDB 重编见 all-stages.csv。
all-stages.csv 保留两版各阶段重复工作与检查点验证。BUILD 标记也可能仅表示执行复制或安装脚本。
逐包耗时按 scripts/pkgbuilder.py 三个并发槽、依赖就绪、提交序号和完成事件重建，包含等待、配置和链接，首批以首次输出为基准，短任务易受缓冲影响。任务可重叠，不能相加作为等待时间。
""",encoding="utf-8-sig")
print(totals,len(summary),len(nodes))

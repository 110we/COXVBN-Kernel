"""Small, dependency-free local web dashboard for the runtime."""
from fastapi.responses import HTMLResponse

DASHBOARD_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>COXVBN Runtime</title>
<style>
:root{color-scheme:dark;--bg:#0b0e12;--panel:#121821;--line:#263241;--muted:#91a0b2;--text:#e7edf5;--accent:#8bd5ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:22px max(18px,calc((100% - 1180px)/2));border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center}
h1{font-size:18px;margin:0;letter-spacing:.08em}main{max-width:1180px;margin:22px auto;padding:0 18px}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}.panel{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px;margin-bottom:14px;min-width:0}
.label{color:var(--muted);font-size:12px}.value{font-size:22px;margin-top:6px;overflow-wrap:anywhere}.small{font-size:12px;color:var(--muted)}
h2{font-size:14px;margin:0 0 14px}.row{display:flex;gap:12px;flex-wrap:wrap}.row>*{flex:1;min-width:180px}
table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:9px 7px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}th{color:var(--muted);font-weight:500}
pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#0a0d11;border:1px solid var(--line);border-radius:8px;padding:12px;max-height:360px;overflow:auto}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#7bdba5;margin-right:7px}.warn{color:#ffcb7a}
@media(max-width:760px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}header{padding:16px 18px}}
@media(max-width:420px){.grid{grid-template-columns:1fr 1fr}.value{font-size:18px}}
</style></head>
<body><header><h1>COXVBN / MODEL RUNTIME</h1><span class="small" id="updated">正在连接…</span></header>
<main>
<section class="grid">
<div class="panel"><div class="label">服务状态</div><div class="value" id="health">—</div><div class="small" id="uptime">—</div></div>
<div class="panel"><div class="label">已注册模型</div><div class="value" id="modelCount">—</div><div class="small" id="loadedCount">—</div></div>
<div class="panel"><div class="label">推理请求</div><div class="value" id="requests">—</div><div class="small" id="active">—</div></div>
<div class="panel"><div class="label">进程内存 RSS</div><div class="value" id="memory">—</div><div class="small" id="pid">—</div></div>
</section>
<section class="panel"><h2>运行引擎与硬件</h2><div class="row"><div><div class="label">推理后端</div><div id="backend">—</div></div><div><div class="label">设备模式</div><div id="device">—</div></div><div><div class="label">运行环境</div><div id="platform">—</div></div><div><div class="label">最近性能</div><div id="performance">—</div></div></div><p class="small" id="reason"></p><pre id="hardware">等待数据…</pre></section>
<section class="panel"><h2>模型列表 / 加载状态</h2><table><thead><tr><th>模型</th><th>格式</th><th>文件</th><th>状态</th><th>运行设备</th><th>操作</th></tr></thead><tbody id="models"><tr><td colspan="5">加载中…</td></tr></tbody></table></section>
<section class="panel"><h2>模型参数与 GGUF 元数据</h2><p class="small">选择模型后显示运行参数和完整 GGUF 元数据；读取信息不会为了展示而强制加载模型权重。</p><button id="tensorToggle" style="margin-left:8px;padding:8px;background:#182433;color:#e7edf5;border:1px solid #34475b;border-radius:6px">读取完整张量清单</button><select id="modelSelect" style="max-width:100%;padding:9px;background:#0a0d11;color:var(--text);border:1px solid var(--line);border-radius:7px"><option value="">选择模型</option></select><pre id="modelInfo">尚未选择模型</pre></section>
<section class="panel"><h2>运行统计</h2><pre id="stats">等待数据…</pre></section>
<p class="small">本面板由 COXVBN Runtime 本地提供，无第三方前端依赖。默认仅监听本机回环地址。</p>
</main>
<script>
const $=id=>document.getElementById(id);
const fmtBytes=n=>n==null?'未知':(n/1073741824).toFixed(2)+' GB';
const fmtTime=n=>{n=Math.max(0,Math.floor(n||0));return Math.floor(n/3600)+'h '+Math.floor(n%3600/60)+'m '+n%60+'s'};
let last=null;
async function refresh(){
 try{
  const r=await fetch('/api/dashboard/status',{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);
  const d=await r.json();last=d;
  $('health').innerHTML='<span class="dot"></span>运行中';$('uptime').textContent='运行 '+fmtTime(d.uptime_seconds);
  $('modelCount').textContent=d.models.length;$('loadedCount').textContent=d.loaded_model_count+' 个已加载 / 上限 '+(d.runtime.max_loaded_models??'—');
  $('requests').textContent=d.metrics.completed_requests;$('active').textContent='当前并发 '+d.metrics.active_requests+' · 失败 '+d.metrics.failed_requests;
  $('memory').textContent=fmtBytes(d.process.memory_rss_bytes);$('pid').textContent='PID '+d.process.pid;
  $('backend').textContent=d.runtime.backend||'未配置';$('device').textContent=d.runtime.device_mode||d.runtime.mode||'未知';
  $('platform').textContent=d.process.platform+' / Python '+d.process.python;
  $('performance').textContent=d.metrics.last_tokens_per_second==null?'暂无':d.metrics.last_tokens_per_second.toFixed(2)+' tok/s';
  $('reason').textContent=(d.runtime.selection_reason||'')+' · 模型驻留文件：'+(d.runtime.loaded_model_file_bytes??0)+' bytes / 预算：'+(d.runtime.model_memory_budget_bytes??'未设置')+' bytes（按 GGUF 文件大小估算，不代表实际 RAM/VRAM）';
  $('hardware').textContent=JSON.stringify(d.runtime.hardware||{},null,2);
  $('stats').textContent=JSON.stringify(d.metrics,null,2);
  $('models').innerHTML=d.models.map(m=>'<tr><td>'+esc(m.name)+'</td><td>'+esc(m.format||'GGUF')+'</td><td>'+esc(m.file_size_human||'未探测')+'</td><td>'+(m.loaded?'已加载':'未加载')+'</td><td>'+esc(m.device_mode||'—')+'</td><td><button data-action='+(m.loaded?'unload':'load')+' data-model='+esc(m.name)+' style="padding:6px 9px;background:#182433;color:#e7edf5;border:1px solid #34475b;border-radius:6px">'+(m.loaded?'卸载':'加载')+'</button> <button data-action="warmup" data-model='+esc(m.name)+' style="padding:6px 9px;background:#182433;color:#e7edf5;border:1px solid #34475b;border-radius:6px">预热</button></td></tr>').join('')||'<tr><td colspan="6">没有注册模型</td></tr>';
  const select=$('modelSelect'),old=select.value;select.innerHTML='<option value="">选择模型</option>'+d.models.map(m=>'<option value="'+esc(m.name)+'">'+esc(m.name)+'</option>').join('');select.value=old;
  
  $('updated').textContent='更新于 '+new Date().toLocaleTimeString();
 }catch(e){$('health').textContent='连接失败';$('updated').textContent=String(e)}
}
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
async function loadModel(name,includeTensors=false){if(!name){$('modelInfo').textContent='尚未选择模型';return}try{const base='/api/dashboard/models/'+encodeURIComponent(name);const responses=await Promise.all([fetch(base),fetch(base+'/metadata?include_tensors='+includeTensors)]);const values=await Promise.all(responses.map(async r=>{const d=await r.json();if(!r.ok)throw Error(d.detail||r.status);return d}));$('modelInfo').textContent=JSON.stringify({runtime:values[0],gguf_inspection:values[1]},null,2)}catch(e){$('modelInfo').textContent=String(e)}}
$('modelSelect').addEventListener('change',e=>loadModel(e.target.value));
$('tensorToggle').addEventListener('click',()=>loadModel($('modelSelect').value,true));
$('models').addEventListener('click',async e=>{const b=e.target.closest('button[data-action]');if(!b)return;b.disabled=true;try{const r=await fetch('/api/dashboard/models/'+encodeURIComponent(b.dataset.model)+'/'+b.dataset.action,{method:'POST'});const d=await r.json();if(!r.ok)throw Error(d.detail||r.status);await refresh();if($('modelSelect').value===b.dataset.model)await loadModel(b.dataset.model);if(b.dataset.action==='warmup')alert('预热完成：'+(d.warmup_elapsed_seconds??'—')+' 秒')}catch(err){alert('操作失败：'+err)}finally{b.disabled=false}});
refresh();setInterval(refresh,2000);
</script></body></html>"""

def dashboard_response() -> HTMLResponse:
    return HTMLResponse(DASHBOARD_HTML)

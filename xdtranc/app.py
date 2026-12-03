import json,secrets
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from engine import inspect_project
TOKEN=secrets.token_urlsafe(24)
PAGE='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>XDtranC 工作台</title><style>body{background:#101827;color:#e4eafa;font:16px system-ui;max-width:1100px;margin:50px auto;padding:20px}section{padding:24px;background:#1b2940;border-radius:12px;margin:20px 0}input{width:65%;padding:12px}button{padding:12px;background:#65dfba;border:0}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:650px;overflow:auto}small{color:#a9bbd9}</style><h1>XDtranC · C++ → 仓颉</h1><small>本地原型 / 启发式分析 / 非正式验收版本</small><section><h2>01 项目导入与切分</h2><label for="path">C++ 项目绝对路径</label><p><input id="path"><button id="go">分析项目</button></p><p id="status" role="status">只读分析，不发送源码到网络。</p></section><section><h2>02 解析结果与源码预览</h2><pre id="result">等待导入项目</pre></section><section><h2>03 转换 · 编译 · 修复 · 测试</h2><p>通过命令行显式批准模型调用和构建命令，所有结果保留在独立运行目录。</p><pre>python engine.py 源码目录 新输出目录 --mode convert --config config.json</pre><small>未安装 SDK 或未接入模型时，不会伪造转换成功。详细步骤见使用说明。</small></section><script>document.getElementById('go').onclick=async()=>{let b=document.getElementById('go');b.disabled=true;let s=document.getElementById('status');s.textContent='正在分析…';try{let r=await fetch('/analyze',{method:'POST',headers:{'Content-Type':'application/json','X-Token':'TOKEN_VALUE'},body:JSON.stringify({path:document.getElementById('path').value})});let d=await r.json();if(!r.ok)throw Error(d.error);document.getElementById('result').textContent=JSON.stringify(d,null,2);s.textContent=`分析完成：${d.source_lines} 行源码，${d.chunks.length} 个片段。尚未转换。`}catch(e){s.textContent='失败：'+e.message}finally{b.disabled=false}};</script></html>'''
class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,kind='application/json; charset=utf-8'):
        raw=data.encode();self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path!='/':self.send(404,'{}');return
        self.send(200,PAGE.replace('TOKEN_VALUE',TOKEN),'text/html; charset=utf-8')
    def do_POST(self):
        if self.path!='/analyze' or self.headers.get('X-Token')!=TOKEN:self.send(403,'{}');return
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<8192:raise ValueError('请求大小异常')
            data=json.loads(self.rfile.read(n));self.send(200,json.dumps(inspect_project(data['path']),ensure_ascii=False))
        except Exception as e:self.send(400,json.dumps({'error':str(e)},ensure_ascii=False))
    def log_message(self,*args):pass
if __name__=='__main__':
    print('http://127.0.0.1:8765',flush=True)
    ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()

// Local-only browser development host. Production uses the Tauri IPC adapter.
import './prepare-assets.mjs';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';

const repo = fileURLToPath(new URL('../',import.meta.url));
const ui = fileURLToPath(new URL('./ui/',import.meta.url));
const stats = process.env.SOLODECK_PREVIEW_STATS || join(repo,'solodeck','.preview-data','results-v1.tsv');
let port = Number(process.env.SOLODECK_PORT || 4178);
const host = '127.0.0.1';
const child = spawn('cargo',['run','--locked','-q','-p','solodeck-bridge','--bin','preview','--',stats],
  {cwd:repo,stdio:['pipe','pipe','inherit'],detached:process.platform!=='win32'});
let queue = [], dead = false;
const lines = createInterface({ input: child.stdout });
lines.on('line',line=>{
  const next=queue.shift();
  if(next) { try { next.resolve(JSON.parse(line)); } catch(error) { next.reject(error); } }
});
child.on('error',fail);
child.stdin.on('error',fail);
child.on('exit',()=>fail(new Error('Rust preview engine stopped')));
function fail(error) { dead=true; for(const pending of queue.splice(0))pending.reject(error); }
function invoke(request) {
  return new Promise((resolve,reject)=>{
    if(dead) { reject(new Error('Rust engine unavailable'));return; }
    queue.push({resolve,reject});child.stdin.write(JSON.stringify(request)+'\n');
  });
}
const mime={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8','.png':'image/png'};
const files = new Set(['/','/index.html','/style.css','/app.js']);
const cardPattern=/^\/assets\/cards\/(?:[2-9TJQKA][shdc]|back)\.png$/;
const server=createServer(async(req,res)=>{
  try {
    if(req.headers.host!==host+':'+port && req.headers.host!=='localhost:'+port) {
      res.writeHead(403);res.end();return;
    }
    const path=new URL(req.url,'http://'+host+':'+port).pathname;
    if(path==='/api'&&req.method==='POST') {
      if(req.headers.origin && !['http://'+host+':'+port,'http://localhost:'+port].includes(req.headers.origin)) {
        res.writeHead(403);res.end();return;
      }
      if(!req.headers['content-type']?.startsWith('application/json')) {
        res.writeHead(415);res.end();return;
      }
      const chunks=[];let size=0;
      for await(const chunk of req) {
        size+=chunk.length;if(size>32*1024){res.writeHead(413);res.end();return;}chunks.push(chunk);
      }
      const result=await invoke(JSON.parse(Buffer.concat(chunks).toString()));
      res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'});
      res.end(JSON.stringify(result));return;
    }
    if(req.method!=='GET'||(!files.has(path)&&!cardPattern.test(path))) {
      res.writeHead(404);res.end();return;
    }
    const relative=path==='/'?'index.html':path.slice(1);
    const type=mime[relative.slice(relative.lastIndexOf('.'))];
    const content=await readFile(join(ui,relative));
    res.writeHead(200,{'Content-Type':type,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'});
    res.end(content);
  }catch(error){res.writeHead(400,{'Content-Type':'application/json'});res.end(JSON.stringify({ok:false,error:String(error.message||error)}));}
});
server.listen(port,host,()=>{
  port=server.address().port;
  console.log('SoloDeck preview: http://'+host+':'+port);
});
let closing=false;
for(const signal of ['SIGINT','SIGTERM'])process.on(signal,async()=>{
  if(closing)return;closing=true;
  server.close();
  // EOF lets the bridge checkpoint any unfinished game before shutdown.
  child.stdin.end();
  if(dead)process.exit(0);
  child.once('exit',()=>process.exit(0));
  setTimeout(()=>{child.kill();process.exit(0);},2000).unref();
});

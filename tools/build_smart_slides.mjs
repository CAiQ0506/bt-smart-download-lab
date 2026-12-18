import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {execFileSync} from 'node:child_process';
const skill='C:/Users/cczcz/.codex/plugins/cache/openai-primary-runtime/presentations/26.1007.11041/skills/presentations';
const {importRuntimeModule}=await import(pathToFileURL(path.join(skill,'container_tools/runtime_helpers.mjs')).href);
const {Presentation,PresentationFile}=await importRuntimeModule('@oai/artifact-tool');
const {applyPresentationChartFont,finalizePresentation}=await import(pathToFileURL(path.join(skill,'container_tools/artifact_tool_utils.mjs')).href);
const workspace='C:/Users/cczcz/Documents/Codex/2026-12-07/d-docx';
const build=path.join(workspace,'work/smart-presentation');await fs.mkdir(build,{recursive:true});
const root='D:/BT智能下载研究';const project='D:/BT客户端实训交付/代码';
const data=JSON.parse(await fs.readFile(path.join(root,'研究结果.json'),'utf8'));
const doc=JSON.parse(await fs.readFile(path.join(root,'report-content.json'),'utf8'));
const python='C:/Users/cczcz/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe';
const deck=Presentation.create({slideSize:{width:1280,height:720}});
const font='宋体',ink='#000000',paper='#FCF4E9',copper='#B77942',green='#4B7C73';
const blank={fill:'none',width:0,style:'solid'};const owners=[];const notes=[];
function txt(slide,value,x,y,w,h,size=25,bold=false){
 const box=slide.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:blank});
 box.text=String(value);box.text.style={typeface:font,fontSize:size,color:ink,bold,insets:0,verticalAlignment:'top'};return box;
}
function base(title,lead,note){const slide=deck.slides.add();slide.background.fill=paper;
 txt(slide,title,60,40,1160,68,43,true);txt(slide,lead,62,120,1154,70,25);
 txt(slide,'计算机系统能力综合实训　智能下载研究',62,675,1060,25,16);
 txt(slide,String(deck.slides.items.length).padStart(2,'0'),1170,675,50,25,16);
 slide.speakerNotes.text=note;notes.push({title,note});return slide;
}
function prose(slide,paragraphs,x=65,y=220,w=1145,size=28,step=113){paragraphs.forEach((v,i)=>txt(slide,v,x,y+i*step,w,step-13,size));}
async function snippet(file,needle,count){const source=(await fs.readFile(path.join(project,'vendor/smart',file),'utf8')).split(/\r?\n/);
 const start=source.findIndex(l=>l.includes(needle));if(start<0)throw Error(needle);
 let lines=source.slice(start,start+count).map(l=>l.trim());
 // Insert whitespace-only C soft wraps at token boundaries, never inside identifiers.
 lines=lines.flatMap(line=>{
   const result=[];let rest=line;
   while(rest.length>62){
     let quote=false,at=-1;
     for(let j=0;j<Math.min(62,rest.length);j++){
       if(rest[j]==='"' && rest[j-1]!=='\\')quote=!quote;
       if(!quote && /[ ,;?:]/.test(rest[j]))at=j+1;
     }
     if(at<1)break;
     result.push(rest.slice(0,at).trim());rest=rest.slice(at).trim();
   }
   if(rest)result.push(rest);return result;
 });
 return {text:lines.join('\n'),label:`${file}　${start+1} 行起`};}
async function algorithm(title,lead,file,needle,count,analysis,note){
 const slide=base(title,lead,note+'\n代码来源：vendor/smart/'+file);
 const code=await snippet(file,needle,count);
 slide.shapes.add({geometry:'rect',position:{left:60,top:219,width:750,height:401},fill:'#F4E4D1',line:blank});
 txt(slide,code.label,78,232,710,30,19,true);
 const codeSize=Math.min(21,345/Math.max(1,code.text.split('\n').length)/1.15);
 txt(slide,code.text,78,277,712,350,codeSize);
 prose(slide,analysis,845,228,372,25,127);
}
function chart(slide,categories,series,ylabel,{x=70,y=224,w=1140,h=370,type='bar'}={}){
 const rounded=series.map(s=>({...s,values:s.values.map(v=>Number(v.toFixed(6)))}));
 const c=slide.charts.add(type,{position:{left:x,top:y,width:w,height:h},categories,series:rounded,
 hasLegend:series.length>1,legend:{position:'bottom',overlay:false,textStyle:{fontSize:20,fill:ink}},
 barOptions:{direction:'column',grouping:'clustered',gapWidth:100},
 chartFill:paper,plotAreaFill:paper,
 xAxis:{textStyle:{fontSize:20,fill:ink},majorGridlines:null},
 yAxis:{title:{text:ylabel,textStyle:{fontSize:20,fill:ink}},textStyle:{fontSize:18,fill:ink},
  numberFormatCode:'0.00',min:0,majorGridlines:{fill:'#D8C8B9',width:.6,style:'solid'}},
 dataLabels:{showValue:true,position:'outEnd',numberFormatCode:'0.00',textStyle:{fontSize:19,fill:ink}}});
 applyPresentationChartFont(c,{fontFamily:font});owners.push(deck.slides.items.length);return c;
}
const pub=v=>data.public.find(r=>r.variant===v);
const down=(v,s)=>data.download.find(r=>r.variant===v&&r.scenario===s);
{
 const slide=base('智能下载策略与性能对比','普通授权名额　工作线程　文件 块与切片优先级',
 '本次补充研究回应老师的新要求。重点不是把一个固定数字写成智能，而是让程序观察、决策、执行并留下证据。第二个数量按用户澄清，是优化后的普通非阻塞 Peer 数量；乐观非阻塞只作为固定探索机制。');
 txt(slide,`${data.total_runs} 次真实协议实验`,65,255,1135,90,57,true);
 prose(slide,['80 文件用于可控策略比较，397 文件用于原种子完整验收。',
 '推荐值取决于供数条件、存储与目标；公开对照通过本机 TCP Peer 完成。'],65,389,1135,29,95);
}
{
 const slide=base('普通授权 连接数量与线程数量','三个量分别控制上传许可、来源覆盖和本机执行资源。',
 'am_choking 控制本机是否给对端上传，peer_choking 控制本机能否向对端下载。增加本机授权不会直接命令远端给我更高下载速度。纯供数种子不向本机下载，因此普通名额必须独立用上传实验测量。教材采用普通名额加单独探索名额的口径，本实验固定探索为1。协议消息语义见 https://www.bittorrent.org/beps/bep_0003.html 。');
 prose(slide,['普通非阻塞 K：对感兴趣的节点发出上传授权；本实验另设 1 个探索名额。',
 'Peer 连接：交换位图、控制消息与请求；被阻塞时连接仍可以保持。',
 'pthread 工作线程 T：轮流处理就绪连接；一个线程可以服务多个 Peer。']);
}
await algorithm('创新点一 普通非阻塞名额反馈学习','把探索与利用用于参数选择，同时保留独立的 Peer 探索机会。',
 'smart_policy.c','double maximum=0;',5,
 ['先取得各档样本，再比较 EWMA 收益。','达到最好估计 95% 时优先少开名额。','后续以 ε=0.1 继续试探，接纳变化的节点。'],
 '普通名额候选为1、2、4、6、8。初始化观察完成后，九成机会利用当前估计，一成试探其他动作。被阻塞的节点缺少上传样本，所以另保留1个固定探索名额，轮换较久未观察的候选。优化前用单窗速率，优化后保留65%旧估计并加入35%新观测。没有感兴趣的对端时，不用下行速率虚构上传名额最优值。短窗探索会付出真实带宽成本。');
await algorithm('创新点二 真实线程池伸缩','连接由工作线程短时领取，控制线程根据反馈创建与回收 pthread。',
 'smart_engine.inc','if(i<target && !running[i])',6,
 ['busy 标志保证一个 Peer 同时只有一个 I/O 所有者。','网络等待在共享锁之外，状态更新在锁内。','退出标志使用原子变量；回收时不持有核心锁。'],
 '旧实现长期把一个连接绑定到一个线程，连接慢就占据该线程。新实现每处理一轮就释放该Peer，再处理其他就绪连接，从而把连接数与线程数分开。控制器探索1、2、4、8、12、16档；窗口反馈以新增校验数据为主。减少时先通知线程结束当前一轮，再join，因此不会一边释放数据一边让线程继续访问。TSAN覆盖了固定和在线伸缩的下载场景。');
await algorithm('创新点三 跨文件优先级映射','文件权重必须映射到真实 SHA-1 校验块，跨文件边界取实际重叠文件的最大权重。',
 'smart_policy.c','int answer=1; long long start=0;',5,
 ['用户权重 1 至 7；默认权重为 1。','只在字节区间有重叠时提升块优先级。','相同权重与稀缺度下，优先接近完成的文件。'],
 '文件不是网络请求或哈希的天然边界。一个piece可能覆盖多个小文件，所以不能直接给文件列表排序后分别下载。本函数用半开区间判断真实重叠，精确边界不产生额外重叠，空文件也不占字节。用户未指定目标时，用相关文件剩余未完成块数作为启发式。同一torrent中所有文件最终都下载，当前原型的权重0跳过文件尚未实现。');
await algorithm('创新点四 稀缺优先与块所有权','先比较用户权重，再比较已知持有者数量，并避免不同 Peer 同时领取同一块。',
 'smart_policy.c','int copies=holders(i)',6,
 ['优先保护不容易再取得的块。','已开始的块优先补齐，尽早校验并释放缓存。','离场或校验失败时释放预留，再由其他来源领取。'],
 '这里是分层贪心规则：文件重要性优先，同等级内使用rarest-first，再以完成文件的剩余块成本打破平局。稀缺度只来自当前已观察的位图，不能预测所有未来离场。块所有权保证正常下载不产生推测性重复请求；失败后的必要重传仍会产生额外字节。离场实验把4个指定块只交给一个来源，再让它停止供数，以检查这种可得性保护。');
await algorithm('创新点五 切片请求窗口自适应','以至多 16 KiB 为请求单位，用观测速率和响应时间调整在途切片数量。',
 'smart_policy.c','double predicted=s->rate*s->rtt/SLICE;',3,
 ['窗口在 4 至 16 个待回切片之间调整。','先补齐当前块，按低偏移形成连续请求。','尾切片使用剩余长度；完成整块后才宣布校验通过。'],
 '带宽时延积近似表示为了填满链路需要多少在途数据。窗口太小会等待返回，太大则增加缓存和失效请求。代码用观测速率乘响应延迟除以16KiB估计切片数，再进行上下限约束。本构造种子的piece为256KiB，通常16切片；公开种子的piece为512KiB，通常32切片。GUI中的16条显示分组不能替代真实的哈希边界。');
await algorithm('创新点六 只同步新增数据覆盖的文件','保留先同步数据再提交位图的顺序，减少没有新数据的文件被反复同步。',
 'parallel.c','unsigned char mask=(unsigned char)',5,
 ['比较两份位图，找出新增完成的块。','只同步新增块覆盖的文件，执行 fdatasync。','同步临时位图并重命名。开关可恢复全部文件同步。'],
 '多文件任务的旧路径在每个piece完成后对所有文件执行fdatasync。397文件和434piece使这条共享路径很昂贵。新实现先找本次新增完成位，沿真实文件区间判断哪些文件被覆盖，只同步这些有新写入的文件，再提交位图。这项性能收益属于I/O提交优化，不能归功于机器学习。--checkpoint-all开关用于相同新内核下的单项消融。');
{
 const slide=base('实验设计与比较口径','正式测速顺序执行，所有可完成的下载逐文件核验 SHA-256。',
 '共129次正式实验：下载主对照60次，旧4线程、同步和探索消融各3次，线程扫描18次，授权扫描33次，公开种子9次。构造载荷80文件40MiB加113字节，固定12个TCP来源；公开种子397文件固定16来源。输出目录每轮全新，位于Ubuntu ext4，关闭GUI动画等待。失败进程运行时间不会当作下载完成耗时。每组三轮不足以判定微小差异显著。');
 prose(slide,['既有工程对照：直接运行保留的旧固定 12 线程二进制。',
 '策略对照与消融：共用新内核，分别关闭优先级、探索或文件同步优化。',
 '独立上传实验：12 个异速接收端，总发送预算 4 MiB/s，普通名额另加 1 个探索名额。']);
}
{
 const slide=base('普通非阻塞名额进入性能平台','优化前后都推荐普通名额 6；更多名额没有持续提高有效上传吞吐。',
 '图中为接收端创建进程起7.5秒固定窗口的已校验有效字节中位数，每档3次，晚到缓冲字节保留在原始记录但不计入窗口。单窗贪心基线和EWMA策略共用新内核，不能称为全部旧二进制时序的逐字复现。二者都在K6进入平台，K8开销继续增加。若限制CPU，可考虑K4并接受约90%的峰值吞吐。自动控制三轮最终都选择6，但窗口包含试探，所以整体吞吐低于预先固定6。');
 chart(slide,['1','2','4','6','8'],data.ordinary.map((item,i)=>({name:i?'优化后 EWMA':'优化前 单窗速率',values:item.groups.map(g=>g.upload.median),fill:i?green:copper})),'有效上传 MiB/s');
 txt(slide,'每档 3 次，图示中位数。普通名额 K 不包含固定的 1 个探索名额。',70,625,1140,38,22);
}
{
 const slide=base('新内核的线程数与资源选择',`已测最快为 ${data.fastest_thread} 线程；1 线程已达到其 98% 以上吞吐，按平台规则推荐 ${data.recommended_thread}。`,
 '这里比较同一个新内核，不能直接沿用旧架构推荐12线程的结论。各档中位耗时约5.32至5.41秒，差距很小。图的柱轴从零开始，避免把很小差距放大为显著优势。更多线程增加RSS，在线方案还会付出探测及创建回收成本。因此给出最快实测档和达到95%性能的资源推荐档。此结果对应本次异速来源和ext4条件，不证明公网最优线程始终为1。');
 chart(slide,data.threads.map(r=>String(r.workers)),[{name:'中位完成耗时',values:data.threads.map(r=>r.seconds.median),fill:copper}],'完整耗时 秒');
 txt(slide,'工作线程数与 Peer 数量独立；每档 3 次，差异与波动详见研究报告。',70,625,1140,38,22);
}
{
 const slide=base('公开种子 397 文件的完整对照','三种实现各完成 3 次下载，所有输出文件均匹配。',
 `原种子保留info字典与434片哈希，只改本地announce。旧12线程中位${pub('old-12').seconds.median.toFixed(3)}秒，新内核固定4线程${pub('fixed').seconds.median.toFixed(3)}秒，在线版${pub('intelligent').seconds.median.toFixed(3)}秒。固定4比在线版稍快，说明总加速主要来自新内核和I/O提交，不能全归因于探索。公网原Tracker没有提供可用Peer，源内容由官方Web Seed取得；本轮测速为16个本机TCP来源，不冒称公网测速。来源 https://archive.org/details/songs_innocence_experience_librivox 。`);
 chart(slide,['旧版12线程','新内核固定4线程','在线智能调度'],[{name:'完整耗时中位数',values:['old-12','fixed','intelligent'].map(v=>pub(v).seconds.median),fill:copper}],'完整耗时 秒');
 txt(slide,'同一内容、16 个来源、每 16 KiB 服务等待 1 ms；每组 3 次。',70,625,1140,38,22);
}
{
 const slide=base('文件优先级让目标更早可用','目标为种子列表末尾文件，权重设为 7；其余文件继续下载。',
 '此图使用80文件的稳定供数场景。原顺序遍历要到靠后块才覆盖目标文件，新策略会较早覆盖它，再利用空闲连接处理其他块。关闭优先级的在线版保持线程控制和存储路径不变，目标时间回到约6秒，支持优先级的作用归因。这里比较的是全部相关piece通过校验且写入的时间，发送切片时间只用于请求顺序图，二者不混用。');
 const cats=['old-12','previous','fixed','intelligent','no-priority'];
 chart(slide,['旧12线程','原选片策略','新内核固定4','在线智能','关闭优先级'],[{name:'目标文件时间',values:cats.map(v=>down(v,'uniform').target.median),fill:green}],'目标文件时间 秒');
 txt(slide,'每组 3 次，图示中位数。目标文件更早可用不等同于全量吞吐更高。',70,625,1140,38,22);
}
{
 const slide=base('稀缺来源离场时的完成率','四个指定块只在一个供数端存在；它在规定时间后停止服务。',
 '旧固定12线程版三轮都缺4块，停留在157/161并以失败退出，不是计时超时。其运行7秒左右不能填入完整下载耗时。原选片策略对照、新内核固定和在线策略三轮都完成，说明稀缺优先在这一可控离场场景保护了可得性。若最后持有者在任何客户端取得数据之前离开，策略也无法恢复不存在的内容。三轮通过不代表已证明所有离场模式的保证。');
 chart(slide,['旧12线程','原选片策略','新内核固定4','在线智能'],[{name:'完成比例',values:['old-12','previous','fixed','intelligent'].map(v=>down(v,'rare-leave').success/3*100),fill:green}],'完成率 百分比');
 txt(slide,'完成率为真实通过次数除以 3；失败记录保留，未混入正常耗时统计。',70,625,1140,38,22);
}
{
 const slide=base('结论与后续验证','智能调度的价值在于可观测和可更新，推荐数量仍有适用条件。',
 '总结三个可验收结果：普通名额在线最终选6；线程与连接解耦后少量线程已接近性能平台；文件权重、稀缺度与切片窗口让目标更早可用并保护所测离场场景。所有129次正式记录保留，3次失败来自旧版稀缺离场，公开种子全部完成。后续优先降低上传限速路径的CPU开销，保存按网络与存储环境分组的历史参数，再研究部分piece的切片级迁移、独立客户端互惠和长期公平性。');
 prose(slide,['数量选择：明确目标、保留探索成本，公布最快档和资源推荐档。',
 '性能归因：网络调度、文件提交和文件优先级分别用消融检验。',
 '后续工作：降低高上传负载的 CPU 开销，复验公网、长期互惠和公平性。']);
}
if(deck.slides.items.length!==15)throw Error('Unexpected slide count');
const previews=path.join(build,'previews');await fs.mkdir(previews,{recursive:true});
for(const [i,slide] of deck.slides.items.entries()){
 const image=await deck.export({slide,format:'png',scale:1});
 await fs.writeFile(path.join(previews,`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await image.arrayBuffer()));
}
const revision=Date.now();
const raw=path.join(build,`raw-${revision}.pptx`);await(await PresentationFile.exportPptx(deck)).save(raw);
const candidate=path.join(build,`candidate-${revision}.pptx`);
execFileSync(python,[path.join(project,'tools/normalize_smart_slides.py'),raw,candidate]);
await fs.mkdir(path.join(build,'release'),{recursive:true});
const finalPath=path.join(build,`release/智能下载研究讲解-${revision}.pptx`);
await finalizePresentation({workspaceDir:workspace,candidatePath:candidate,finalPath,pythonExecutable:python,
 integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],
 requiredNativeChartOwnerSlides:owners,fontPolicy:{basis:'user_request',families:[font]},
 materializeLiteralChartWorkbooks:true,verifyArtifactToolImport:true,receiptPath:path.join(build,`validation-${revision}.json`)});
// Workbook materialization may restore unused master defaults; normalize the
// portable package and validate again without rebuilding its chart workbooks.
const normalizedPath=path.join(build,`normalized-${revision}.pptx`);
execFileSync(python,[path.join(project,'tools/normalize_smart_slides.py'),finalPath,normalizedPath]);
const strictFinalPath=path.join(build,`release/智能下载研究讲解-宋体-${revision}.pptx`);
await finalizePresentation({workspaceDir:workspace,candidatePath:normalizedPath,finalPath:strictFinalPath,pythonExecutable:python,
 integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],
 requiredNativeChartOwnerSlides:owners,fontPolicy:{basis:'user_request',families:[font]},
 materializeLiteralChartWorkbooks:false,verifyArtifactToolImport:true,receiptPath:path.join(build,`validation-strict-${revision}.json`)});
await fs.copyFile(strictFinalPath,path.join(root,'智能下载研究讲解.pptx'));
await fs.writeFile(path.join(root,'智能下载研究讲稿.md'),notes.map((n,i)=>`## 第${i+1}页 ${n.title}\n\n${n.note}`).join('\n\n'),'utf8');
console.log(JSON.stringify({slides:deck.slides.items.length,charts:owners.length,output:path.join(root,'智能下载研究讲解.pptx')}));

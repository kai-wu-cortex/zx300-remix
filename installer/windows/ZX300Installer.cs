// Native Windows 10/11 GUI; uses the OS .NET Framework, no external GUI runtime.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

internal static class Program {
    [STAThread] static int Main(string[] args) {
        Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false);
        try {
            bool test=args.Contains("--ui-smoke-test"), preview=args.Contains("--preview");
            using(var form=new InstallerForm(preview||test)) {
                if(test) {
                    form.Show(); Application.DoEvents(); System.Threading.Thread.Sleep(300); Application.DoEvents(); form.TestLayout();
                    string path=args.Length>1?args[1]:"windows-installer.png";
                    using(var bitmap=new Bitmap(form.Width,form.Height)) { form.DrawToBitmap(bitmap,new Rectangle(Point.Empty,form.Size));bitmap.Save(path,ImageFormat.Png); }
                    form.Close(); return 0;
                }
                Application.Run(form); return 0;
            }
        } catch(Exception e) { if(args.Contains("--ui-smoke-test")){Console.Error.WriteLine(e.ToString());return 1;} MessageBox.Show(e.Message,"ZX300 Remix",MessageBoxButtons.OK,MessageBoxIcon.Error);return 1; }
    }
}

internal sealed class InstallerForm : Form {
    readonly string root=AppDomain.CurrentDomain.BaseDirectory;
    readonly bool preview;
    readonly JavaScriptSerializer json=new JavaScriptSerializer();
    readonly Color ink=Color.FromArgb(23,36,48), muted=Color.FromArgb(96,110,122), accent=Color.FromArgb(0,113,96);
    TextBox work; Label device, deviceDetail, status, instructions, percent; ProgressBar progress;
    CheckBox confirmed,stockConfirmed,forceStock,skipBackup; Button start,probe,backup,resume,verify,rollback,revert,choose,cancel,reportButton;
    TextBox logView; Panel logPanel; readonly List<Button> buttons=new List<Button>(); readonly List<Label> stepLabels=new List<Label>();
    Process child; bool busy,cancellable,auditIncomplete; string kind="disconnected",mode="none",deviceKey="",revertDir=""; StreamWriter log;
    public InstallerForm(bool demo) {
        preview=demo;Text="ZX300 Remix · Windows 安装向导";Name="ZX300Installer";
        Font=new Font(Environment.OSVersion.Platform==PlatformID.Win32NT?"Microsoft YaHei UI":"WenQuanYi Micro Hei",9F);BackColor=Color.FromArgb(244,247,249);ForeColor=ink;
        AutoScaleMode=AutoScaleMode.Dpi;ClientSize=new Size(1120,780);MinimumSize=new Size(1000,740);StartPosition=FormStartPosition.CenterScreen;
        Build();work.TextChanged+=(s,e)=>UpdateButtons();
        FormClosing+=(s,e)=>{if(busy){e.Cancel=true;MessageBox.Show(this,cancellable?"请先点击“取消备份”等待读取停止，再关闭窗口。":"安装正在执行，请勿拔线或关闭窗口。日志和事务会持续保存。","任务正在进行",MessageBoxButtons.OK,MessageBoxIcon.Information);}};
        Shown+=(s,e)=>{if(preview) Demo();else StartAction("probe");};
    }
    Label TextLabel(string text,float size,Color color,bool bold=false) { return new Label{Text=text,AutoSize=false,ForeColor=color,Font=new Font(Font.FontFamily,size,bold?FontStyle.Bold:FontStyle.Regular),TextAlign=ContentAlignment.MiddleLeft}; }
    Button ActionButton(string text,Action action,bool primary=false) {
        var b=new Button{Text=text,AutoSize=false,Height=42,Width=122,FlatStyle=FlatStyle.Flat,BackColor=primary?accent:Color.White,ForeColor=primary?Color.White:ink,Cursor=Cursors.Hand,Margin=new Padding(0,0,9,0),UseVisualStyleBackColor=false};
        b.FlatAppearance.BorderColor=primary?accent:Color.FromArgb(212,221,226);b.Click+=(s,e)=>action();buttons.Add(b);return b;
    }
    void Build() {
        var side=new Panel{Dock=DockStyle.Left,Width=224,BackColor=ink,Padding=new Padding(26,28,20,24)};Controls.Add(side);
        var brand=TextLabel("ZX300\nREMIX",24,Color.White,true);brand.Bounds=new Rectangle(26,25,174,96);side.Controls.Add(brand);
        var version=TextLabel("WINDOWS 安装向导\n0.5.6 · 完整离线",9,Color.FromArgb(152,180,185));version.Bounds=new Rectangle(28,124,170,55);side.Controls.Add(version);
        string[] steps={"01  识别设备与固件","02  备份当前系统","03  安装 Wampy / ADB","04  安装 Remix","05  重启与启动检查"};
        for(int i=0;i<steps.Length;i++){var l=TextLabel(steps[i],10,i==0?Color.FromArgb(116,228,193):Color.FromArgb(203,214,220),i==0);l.Bounds=new Rectangle(26,224+i*54,180,45);side.Controls.Add(l);stepLabels.Add(l);}
        var hint=TextLabel("无需输入命令\n\n备份和安装记录始终保留。\n需要按键或重连时，\n向导会显示具体操作。",9,Color.FromArgb(164,184,193));hint.Bounds=new Rectangle(26,542,180,170);side.Controls.Add(hint);
        var body=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(28,20,28,18),ColumnCount=1,RowCount=9,AutoScroll=true,AutoScrollMinSize=new Size(0,826)};body.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        int[] heights={76,70,118,108,32,32,76,140};foreach(int h in heights)body.RowStyles.Add(new RowStyle(SizeType.Absolute,h));body.RowStyles.Add(new RowStyle(SizeType.Absolute,36));Controls.Add(body);body.BringToFront();
        var heading=new Panel{Dock=DockStyle.Fill};var title=TextLabel("ZX300 Remix 安装与恢复",22,ink,true);title.Name="HeadingTitle";title.Dock=DockStyle.Top;title.Height=42;heading.Controls.Add(title);var sub=TextLabel("识别、备份、安装与恢复，都在这里完成。",10,muted);sub.Name="HeadingSubtitle";sub.Dock=DockStyle.Bottom;sub.Height=28;heading.Controls.Add(sub);body.Controls.Add(heading,0,0);
        var folder=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2,RowCount=2};folder.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));folder.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,100));folder.RowStyles.Add(new RowStyle(SizeType.Absolute,24));folder.RowStyles.Add(new RowStyle(SizeType.Absolute,36));
        var fl=TextLabel("工作目录 · 保存备份、日志和安装记录",9,muted);fl.Dock=DockStyle.Fill;folder.Controls.Add(fl,0,0);folder.SetColumnSpan(fl,2);
        work=new TextBox{Dock=DockStyle.Fill,Text=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"ZX300 Remix","Installer"),Margin=new Padding(0,3,10,0)};folder.Controls.Add(work,0,1);
        choose=ActionButton("选择目录",ChooseFolder);choose.Dock=DockStyle.Fill;choose.Height=30;folder.Controls.Add(choose,1,1);body.Controls.Add(folder,0,1);
        var card=new Panel{Dock=DockStyle.Fill,BackColor=Color.White,Padding=new Padding(16,12,16,10),Margin=new Padding(0,4,0,8)};
        device=TextLabel("正在检测 ZX300…",15,ink,true);device.Dock=DockStyle.Top;device.Height=34;card.Controls.Add(device);
        deviceDetail=TextLabel("只读取设备信息，不会开始刷写。",9,muted);deviceDetail.Dock=DockStyle.Fill;deviceDetail.Padding=new Padding(0,4,0,0);card.Controls.Add(deviceDetail);deviceDetail.BringToFront();body.Controls.Add(card,0,2);
        var notice=new Panel{Dock=DockStyle.Fill,BackColor=Color.FromArgb(231,240,236),Padding=new Padding(16,8,16,8),Margin=new Padding(0,0,0,8)};
        status=TextLabel("准备就绪",12,accent,true);status.Dock=DockStyle.Top;status.Height=30;notice.Controls.Add(status);
        instructions=TextLabel("连接 USB。未安装 Wampy 时开启大容量存储；已有 ADB 可直接检测，也支持 ADB 与存储同时可见。",10,ink);instructions.Dock=DockStyle.Fill;notice.Controls.Add(instructions);instructions.BringToFront();body.Controls.Add(notice,0,3);
        confirmed=new CheckBox{Text="同意当前选择的安装或恢复操作及备份；已停止播放，并保持供电。",Dock=DockStyle.Fill,AutoSize=false};confirmed.CheckedChanged+=(s,e)=>UpdateButtons();body.Controls.Add(confirmed,0,4);
        stockConfirmed=new CheckBox{Text="播放器显示 Sony 2.02，当前未使用 Walkman One（或已按对应 StockRevert 完成恢复）。",Dock=DockStyle.Fill,AutoSize=false};stockConfirmed.CheckedChanged+=(s,e)=>UpdateButtons();body.Controls.Add(stockConfirmed,0,5);
        var options=new Panel{Dock=DockStyle.Fill};
        forceStock=new CheckBox{Text="强制按官方 2.02 继续（仅跳过 USB 版本识别，仍校验机型和固件程序）",Dock=DockStyle.Top,Height=32};
        skipBackup=new CheckBox{Text="跳过系统区域备份（引导时仍备份 boot，安装时仍备份入口）",Dock=DockStyle.Bottom,Height=32};
        forceStock.CheckedChanged+=(s,e)=>UpdateButtons();skipBackup.CheckedChanged+=(s,e)=>UpdateButtons();
        options.Controls.Add(forceStock);options.Controls.Add(skipBackup);body.Controls.Add(options,0,6);
        var actions=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=true,FlowDirection=FlowDirection.LeftToRight,Padding=new Padding(0,2,0,0)};
        start=ActionButton("备份并安装 Remix",()=>{if(kind=="installed")StartAction("inspect-existing");else ConfirmStart("install");},true);start.Width=194;actions.Controls.Add(start);
        probe=ActionButton("重新检测",()=>StartAction("probe"));actions.Controls.Add(probe);
        backup=ActionButton("仅备份系统",()=>ConfirmStart("backup"));actions.Controls.Add(backup);
        resume=ActionButton("继续上次安装",()=>ConfirmStart(HasUninstall()?"uninstall-stock":"resume"));resume.Width=138;actions.Controls.Add(resume);
        revert=ActionButton("原厂恢复说明",()=>{if(kind=="walkman-one"||kind=="walkman-one-markers")OpenRevert();else if(kind=="installed"||kind=="wampy-ready"||HasUninstall())ConfirmStart("uninstall-stock");else OpenRevert();});revert.Width=138;actions.Controls.Add(revert);
        verify=ActionButton("启动检查",()=>{if(HasUninstall())ConfirmStart("confirm-stock-restored");else StartAction(kind=="installed"?"rollback-check":"verify");});actions.Controls.Add(verify);
        rollback=ActionButton("回退 Remix",()=>ConfirmStart("rollback"));actions.Controls.Add(rollback);
        reportButton=ActionButton("查看检查报告",()=>{string p=Path.Combine(work.Text,"existing-remix-check.txt");if(!preview&&File.Exists(p))Process.Start(new ProcessStartInfo(p){UseShellExecute=true});});actions.Controls.Add(reportButton);
        var logs=ActionButton("查看日志",()=>{logPanel.Visible=!logPanel.Visible;});actions.Controls.Add(logs);
        cancel=ActionButton("取消备份",CancelBackup);actions.Controls.Add(cancel);body.Controls.Add(actions,0,7);
        var bottom=new Panel{Dock=DockStyle.Fill};progress=new ProgressBar{Dock=DockStyle.Top,Height=6,Maximum=1000};bottom.Controls.Add(progress);
        percent=TextLabel("全部安装组件已内置 · 无需联网下载依赖",9,muted);percent.Dock=DockStyle.Top;percent.Height=30;bottom.Controls.Add(percent);percent.BringToFront();body.Controls.Add(bottom,0,8);
        logPanel=new Panel{Dock=DockStyle.Bottom,Height=180,Visible=false,Padding=new Padding(12),BackColor=ink};logView=new TextBox{Dock=DockStyle.Fill,Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,BackColor=ink,ForeColor=Color.White,Font=new Font("Consolas",9)};logPanel.Controls.Add(logView);Controls.Add(logPanel);logPanel.BringToFront();UpdateButtons();
    }
    void ChooseFolder(){using(var d=new FolderBrowserDialog{Description="选择保存安装记录和系统备份的目录；恢复时选回原目录。",SelectedPath=work.Text})if(d.ShowDialog(this)==DialogResult.OK)work.Text=d.SelectedPath;}
    bool HasCustom(){return work!=null&&(File.Exists(Path.Combine(work.Text,"force-state.json"))||File.Exists(Path.Combine(work.Text,"modifications.json")));}
    bool HasInstall(){return work!=null&&!HasCustom()&&(File.Exists(Path.Combine(work.Text,"setup-state.json"))||File.Exists(Path.Combine(work.Text,"windows-session.json")));}
    bool HasEntryBackup(){return work!=null&&File.Exists(Path.Combine(work.Text,"remix-backup","receipt.json"));}
    bool HasUninstall(){return work!=null&&File.Exists(Path.Combine(work.Text,"uninstall-state.json"));}
    void UpdateButtons(){
        foreach(var b in buttons)b.Enabled=!busy;work.Enabled=!busy;confirmed.Enabled=!busy;stockConfirmed.Enabled=!busy&&(kind!="installed"||HasUninstall());forceStock.Enabled=!busy&&kind=="unknown"&&mode=="storage";skipBackup.Enabled=!busy&&kind!="installed";
        start.Enabled=!busy&&((kind=="installed"&&mode=="adb")||(confirmed.Checked&&(kind=="stock"||kind=="wampy-ready"||(kind=="stock-candidate"&&stockConfirmed.Checked)||(kind=="unknown"&&mode=="storage"&&stockConfirmed.Checked&&forceStock.Checked))));
        start.Text=kind=="installed"?"检查已有 Remix":skipBackup.Checked?"跳过系统备份并安装":"备份并安装 Remix";
        backup.Enabled=!busy&&confirmed.Checked&&kind!="disconnected"&&(mode=="storage"||mode=="adb");
        resume.Enabled=!busy&&confirmed.Checked&&(HasInstall()||HasUninstall());rollback.Enabled=!busy&&confirmed.Checked&&HasEntryBackup()&&!HasUninstall();
        revert.Text=(kind=="installed"||kind=="wampy-ready"||HasUninstall())&&kind!="walkman-one"&&kind!="walkman-one-markers"?"卸载恢复原厂":"原厂恢复说明";
        resume.Text=HasUninstall()?"继续卸载流程":kind=="installed"&&!HasInstall()?"无需重复安装":"继续上次安装";
        verify.Text=HasUninstall()?"确认原厂启动":kind=="installed"?"回退预检":"启动检查";
        if(reportButton!=null)reportButton.Enabled=!busy&&File.Exists(Path.Combine(work.Text,"existing-remix-check.txt"));
        string[] labels=kind=="installed"?new[]{"01  识别已有 Remix","02  校验组件与运行状态","03  核验原事务与备份","04  保留、回退或卸载","05  人工功能验收"}:new[]{"01  识别设备与固件","02  备份当前系统","03  安装 Wampy / ADB","04  安装 Remix","05  重启与启动检查"};
        for(int i=0;i<stepLabels.Count;i++)stepLabels[i].Text=labels[i];
        if(HasUninstall()){verify.Enabled=!busy&&confirmed.Checked&&stockConfirmed.Checked;if(kind!="installed")start.Enabled=false;}
        cancel.Enabled=busy&&cancellable;
    }
    void ConfirmStart(string action){
        if(action=="uninstall-stock"&&!confirmed.Checked){MessageBox.Show(this,"请先勾选设备操作确认。","卸载恢复",MessageBoxButtons.OK,MessageBoxIcon.Information);return;}
        string text=action=="uninstall-stock"?"卸载 Remix 并恢复 Sony 启动：先校验本机原始入口，备份 boot，归档应用、账号、缓存和旧事务，再运行内置匹配的 Wampy 卸载包。升级会经过两次启动，期间请勿拔线。\n\n若基础固件是 Walkman One，随后仍需使用对应 StockRevert。缺少可靠备份时停止，不会猜测原厂文件。此操作不是整机分区镜像重刷。\n\n卸载后的数据保留在归档，重新安装不会自动导入。继续？":action=="confirm-stock-restored"?"请确认：播放器已正常进入 Sony，系统信息为官方 2.02，Remix 入口已消失，HOLD 不再启动 Wampy；如曾使用 Walkman One，已完成对应 StockRevert。\n\nADB 可用时检查系统文件；只有存储连接时记录你的人工确认，不会声称已校验整机固件。继续？":action=="rollback"?"恢复安装 Remix 前的 Wampy/Sony 入口。账号和媒体缓存保留；这不是整机恢复原厂。继续？":action=="resume"?"使用所选工作目录中的原事务继续。若 Remix 脚本在写入前退出，将核对同一设备、入口备份及已暂存文件，再继续安装；不会重刷 Wampy。部分写入或证据不完整时停止，保留记录。完成后正常重启一次。继续？":action=="backup"?"读取约 2.68 GiB 的系统恢复备份，不含完整音乐库。向导将提示按键进入备份模式。继续？":"开始备份当前系统，然后安装 Wampy、自动开启 USB ADB 并安装 Remix。需要按实体键时会提示，升级过程中请勿拔线。继续？";
        if(action=="install") {
            if(forceStock.Checked)text="已手动确认官方 2.02，将跳过 USB 版本识别。机型、原厂程序及接口哈希仍会检查。\n\n"+text;
            if(skipBackup.Checked)text="本次跳过系统区域备份，不读取整段系统恢复镜像。仅保留 boot 和 Remix 入口备份，无法替代完整系统恢复。\n\n安装 Wampy、自动开启 ADB 并安装 Remix；升级中请勿拔线。继续？"+(forceStock.Checked?"\n\n同时按手动确认的官方 2.02 继续。":"");
        }
        if(MessageBox.Show(this,text,"确认设备操作",MessageBoxButtons.OKCancel,MessageBoxIcon.Information)==DialogResult.OK)StartAction(action);
    }
    void OpenRevert(){
        string text="检测到 Walkman One 时，本向导不会直接安装。\n\n先保存当前系统备份；使用当前固件附带的 CFW\\StockRevert，按其说明恢复并正常重启。不要使用其他型号的恢复包，也不要删除 CFW 文件夹伪装原厂。\n\n恢复完成后开启 USB 大容量存储，再点击“重新检测”。若仍有残留标记，需按上游说明核实；不会猜测或强刷。";
        MessageBox.Show(this,text,"恢复 Sony 原厂",MessageBoxButtons.OK,MessageBoxIcon.Information);
        if(!preview&&revertDir.Length>0&&Directory.Exists(revertDir))Process.Start(new ProcessStartInfo(revertDir){UseShellExecute=true});
    }
    static string Quote(string s) {
        var b=new StringBuilder("\"");int slashes=0;
        foreach(char c in s){if(c=='\\'){slashes++;continue;}if(c=='"'){b.Append('\\',slashes*2+1);b.Append(c);}else{b.Append('\\',slashes);b.Append(c);}slashes=0;}
        b.Append('\\',slashes*2);b.Append('"');return b.ToString();
    }
    void StartAction(string action){
        if(busy)return;if(action=="probe"){kind="disconnected";mode="none";device.Text="正在重新检测 ZX300…";deviceDetail.Text="ADB 与大容量存储可以同时可见；检测不会触发安装。";}if(preview){AppendLog("预览模式：未执行 "+action+"，未连接 USB。");return;}
        try{
            string workspace=Path.GetFullPath(work.Text);Directory.CreateDirectory(workspace);string logs=Path.Combine(workspace,"logs");Directory.CreateDirectory(logs);
            string stamp=DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+Guid.NewGuid().ToString("N").Substring(0,8);
            string request=Path.Combine(logs,stamp+".request.json");
            File.WriteAllText(request,json.Serialize(new{action=action,work=workspace,confirmed=confirmed.Checked,driver_consent=confirmed.Checked,stock_confirmed=stockConfirmed.Checked,force_stock=forceStock.Checked,skip_system_backup=skipBackup.Checked,skip_backup_ack=skipBackup.Checked&&action=="install",uninstall_ack=action=="uninstall-stock"}),new UTF8Encoding(false));
            log=new StreamWriter(Path.Combine(logs,stamp+".jsonl"),false,new UTF8Encoding(false));log.AutoFlush=true;
            var info=new ProcessStartInfo(Path.Combine(root,"runtime","python","python.exe"),"-I -B -X utf8 -u "+Quote(Path.Combine(root,"installer","windows_backend.py"))+" --request "+Quote(request)){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
            child=new Process{StartInfo=info,EnableRaisingEvents=true};auditIncomplete=false;busy=true;cancellable=false;UpdateButtons();progress.Style=ProgressBarStyle.Marquee;
            child.OutputDataReceived+=(s,e)=>{if(e.Data!=null)QueueLine(e.Data);};child.ErrorDataReceived+=(s,e)=>{if(e.Data!=null)QueueLine(json.Serialize(new{kind="log",message=e.Data}));};
            child.Exited+=(s,e)=>Task.Run(()=>{child.WaitForExit();int exit=child.ExitCode;BeginInvoke((Action)(()=>{busy=false;cancellable=false;progress.Style=ProgressBarStyle.Continuous;if(exit!=0&&!auditIncomplete&&status.Text!="操作已停止"){status.Text="已停止，请保留备份和记录";instructions.Text="查看下方日志了解原因。不要删除工作目录后重新刷机。";logPanel.Visible=true;}if(log!=null){log.Dispose();log=null;}UpdateButtons();}));});
            if(!child.Start())throw new IOException("无法启动内置 Python");child.BeginOutputReadLine();child.BeginErrorReadLine();
        }catch(Exception ex){busy=false;if(log!=null){log.Dispose();log=null;}UpdateButtons();MessageBox.Show(this,ex.Message,"无法启动安装任务",MessageBoxButtons.OK,MessageBoxIcon.Error);}
    }
    void QueueLine(string line){if(!IsDisposed&&IsHandleCreated)BeginInvoke((Action)(()=>HandleLine(line)));}
    void AppendLog(string line){logView.AppendText(line+Environment.NewLine);}
    static string Value(Dictionary<string,object> e,string key,string fallback=""){object x;return e.TryGetValue(key,out x)&&x!=null?Convert.ToString(x):fallback;}
    void HandleLine(string line){
        if(log!=null)log.WriteLine(line);
        try{var e=json.Deserialize<Dictionary<string,object>>(line);string type=Value(e,"kind");
            if(type=="device"){string nextKey=Value(e,"mode")+":"+Value(e,"identity");if(nextKey!=deviceKey){stockConfirmed.Checked=false;forceStock.Checked=false;skipBackup.Checked=false;}deviceKey=nextKey;mode=Value(e,"mode");kind=Value(e,"kind_name",Value(e,"firmware"));device.Text=Value(e,"model","ZX300")+" · "+Value(e,"identity");deviceDetail.Text=Value(e,"detail");revertDir=Value(e,"revert_dir");UpdateButtons();}
            if(type=="phase"||type=="progress"){status.Text=Value(e,"title");string detail=Value(e,"detail");if(detail.Length>0)instructions.Text=detail;object raw;if(e.TryGetValue("progress",out raw)){double v=Convert.ToDouble(raw);progress.Style=ProgressBarStyle.Continuous;progress.Value=Math.Max(0,Math.Min(1000,(int)(v*1000)));percent.Text=((int)(v*100))+"% · 日志和备份保存在工作目录";}if(e.ContainsKey("cancellable")){cancellable=Convert.ToBoolean(e["cancellable"]);UpdateButtons();}}
            if(type=="audit-incomplete"){auditIncomplete=true;status.Text="组件核验未通过";instructions.Text=Value(e,"message");AppendLog(Value(e,"message")+"\r\n"+Value(e,"detail"));logPanel.Visible=true;}
            if(type=="error"){status.Text="操作已停止";instructions.Text=Value(e,"message");AppendLog(Value(e,"message")+"\r\n"+Value(e,"detail"));logPanel.Visible=true;}
            if(type=="complete"){progress.Style=ProgressBarStyle.Continuous;if(Value(e,"action")!="uninstall-stock")progress.Value=1000;if(Value(e,"action")=="probe"){status.Text=kind=="installed"?"已有 Remix，进入维护检查":"设备检测完成";if(kind=="installed")instructions.Text="选择原工作目录并点击“检查已有 Remix”。可完整核验组件、查看备份和回退条件；不会再次执行首次安装。";}}
            if(type=="log")AppendLog(Value(e,"message"));
        }catch{AppendLog(line);}
    }
    void CancelBackup(){if(!cancellable)return;File.WriteAllText(Path.Combine(Path.GetFullPath(work.Text),"cancel-backup"),"cancel");cancel.Enabled=false;instructions.Text="正在停止只读备份，部分文件和日志会保留。";}
    void Demo(){mode="storage";kind="stock-candidate";device.Text="NW-ZX300 · Sony 2.02";deviceDetail.Text="USB 版本符合原厂基线。安装前会再次核对物理机型与系统程序，检测到 Walkman One 时先引导恢复原厂。";status.Text="设备已识别，准备开始";instructions.Text="点击“备份并安装 Remix”后，按提示进入备份模式。系统备份、Wampy、ADB 和 Remix 将按顺序进行。";confirmed.Checked=true;stockConfirmed.Checked=true;UpdateButtons();}
    public void TestLayout(){Demo();
        var title=Controls.Find("HeadingTitle",true)[0];var subtitle=Controls.Find("HeadingSubtitle",true)[0];
        if(title.Bounds.IntersectsWith(subtitle.Bounds)||forceStock.Bounds.IntersectsWith(skipBackup.Bounds))throw new Exception("Installer labels must not overlap");
        if(start.Width<170||start.Height<40||!start.Enabled||!device.Visible)throw new Exception("GUI layout/self-test failed");kind="walkman-one";UpdateButtons();if(start.Enabled)throw new Exception("Walkman One must block direct installation");kind="stock-candidate";stockConfirmed.Checked=false;UpdateButtons();if(start.Enabled)throw new Exception("Ambiguous stock must need confirmation");stockConfirmed.Checked=true;UpdateButtons();
        kind="unknown";mode="storage";forceStock.Checked=false;UpdateButtons();if(start.Enabled)throw new Exception("Unknown firmware needs manual override");
        forceStock.Checked=true;skipBackup.Checked=true;UpdateButtons();if(!start.Enabled)throw new Exception("Manual stock and backup skip must be usable together");
        mode="adb";UpdateButtons();if(start.Enabled)throw new Exception("Unknown executable hash cannot be overridden");
        kind="walkman-one";mode="storage";UpdateButtons();if(start.Enabled)throw new Exception("Manual override must not bypass Walkman One");
        kind="installed";mode="adb";confirmed.Checked=false;UpdateButtons();
        if(!start.Enabled||start.Text!="检查已有 Remix"||skipBackup.Enabled||revert.Text!="卸载恢复原厂"||verify.Text!="回退预检")throw new Exception("Existing Remix must offer a read-only entry without stock confirmation");
        mode="storage";UpdateButtons();if(start.Enabled)throw new Exception("Existing storage needs ADB for inspection");
        string previous=work.Text;string tmp=Path.Combine(Path.GetTempPath(),"zx300-uninstall-ui-"+Guid.NewGuid().ToString("N"));
        try {
            Directory.CreateDirectory(tmp);File.WriteAllText(Path.Combine(tmp,"uninstall-state.json"),"{}");work.Text=tmp;
            kind="stock-candidate";confirmed.Checked=true;stockConfirmed.Checked=false;UpdateButtons();
            if(start.Enabled||verify.Enabled||verify.Text!="确认原厂启动"||resume.Text!="继续卸载流程")throw new Exception("Uninstall journal must keep recovery controls and block fresh installation");
            stockConfirmed.Checked=true;UpdateButtons();if(!verify.Enabled)throw new Exception("Factory confirmation requires both acknowledgements");
        } finally {work.Text=previous;Directory.Delete(tmp,true);}
        HandleLine("{\"kind\":\"audit-incomplete\",\"message\":\"fixture\"}");if(!auditIncomplete||status.Text!="组件核验未通过")throw new Exception("Partial audit must not be shown as success");auditIncomplete=false;logPanel.Visible=false;
        forceStock.Checked=false;skipBackup.Checked=false;Demo();
    }
}

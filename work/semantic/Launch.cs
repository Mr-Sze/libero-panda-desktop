using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using System.Reflection;

[assembly: AssemblyTitle("Panda 语义控制")]
[assembly: AssemblyProduct("Semantic LIBERO")]
[assembly: AssemblyVersion("1.0.0.0")]
internal static class PandaDesktop {
    [STAThread]
    static int Main() {
        bool created;
        using (var gate = new System.Threading.Mutex(true,@"Local\SimSemantic_Panda_1213",out created)) {
            if (!created) {
                MessageBox.Show("Panda 语义控制已运行，请在任务栏中切回演示窗口。","Semantic");
                return 0;
            }
            return Run();
        }
    }
    static int Run() {
        var app=AppDomain.CurrentDomain.BaseDirectory;
        var work=Path.GetFullPath(Path.Combine(app,@"..\work"));
        var env=Path.Combine(work,"env");
        var python=Path.Combine(env,"python.exe");
        var source=Path.Combine(app,"Semantic.py");
        try {
            if (!File.Exists(python) || !File.Exists(source))
                throw new FileNotFoundException("找不到本地仿真环境，请保留原项目的 work 和 outputs 目录。");
            var info=new ProcessStartInfo(python,"-B -s -X utf8 Semantic.py");
            info.WorkingDirectory=app;
            info.UseShellExecute=false;
            info.CreateNoWindow=true;
            info.RedirectStandardError=true;
            info.StandardErrorEncoding=System.Text.Encoding.UTF8;
            info.RedirectStandardOutput=true;
            info.EnvironmentVariables["PATH"]=env+";"+Path.Combine(env,@"Library\bin")+";"+Environment.GetEnvironmentVariable("PATH");
            info.EnvironmentVariables.Remove("PYTHONHOME");
            info.EnvironmentVariables.Remove("PYTHONPATH");
            using(var child=Process.Start(info)){
                child.BeginOutputReadLine();
                var errors=child.StandardError.ReadToEnd();
                child.WaitForExit();
                if (child.ExitCode==0) return 0;
                var log=Path.Combine(work,"Semantic-error.log");
                File.WriteAllText(log,DateTime.Now.ToString("s")+"  "+child.ExitCode+Environment.NewLine+errors);
                throw new Exception("仿真窗口已意外关闭。错误信息已保存到\n"+log);
            }
        } catch(Exception ex) {
            MessageBox.Show(ex.Message,"Panda 语义控制",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}



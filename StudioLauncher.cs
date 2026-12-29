using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;
[assembly: AssemblyTitle("Jiangtherapee To Foveon")]
[assembly: AssemblyProduct("Jiangtherapee To Foveon")]
[assembly: AssemblyVersion("1.3.0.0")]
static class StudioLauncher {
    [STAThread] static int Main(string[] args) {
        bool check = args.Length == 1 && args[0] == "--self-check";
        try {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string python = Environment.GetEnvironmentVariable("JTF_PYTHON") ??
                Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"Programs\Python\Python310\pythonw.exe");
            string script = Path.Combine(root, "studio.py");
            if(!File.Exists(script) || !Directory.Exists(Path.Combine(root,"qt_runtime"))) throw new FileNotFoundException("请将 GUI 与 studio.py、qt_runtime 保存在同一项目目录。");
            if(!File.Exists(python)) throw new FileNotFoundException("请检查本机 Python 3.10 路径或 JTF_PYTHON。");
            if(args.Length>1) throw new ArgumentException("每次打开一张 RAW 或一份参数文件。");
            string options = "-B -X utf8 \"" + script + "\"";
            if(check) options += " --self-check";
            else if(args.Length==1) {
                string file = Path.GetFullPath(args[0]);
                if(!File.Exists(file)) throw new FileNotFoundException("找不到原片或参数文件。\n"+file);
                options += " \"" + file + "\"";
            }
            var s = new ProcessStartInfo(python,options);
            s.UseShellExecute=false;s.CreateNoWindow=true;s.WorkingDirectory=root;
            s.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"]="1";
            s.EnvironmentVariables["TEMP"]=s.EnvironmentVariables["TMP"]=@"E:\Temp\bcm18";
            s.EnvironmentVariables["OPENBLAS_NUM_THREADS"]="1";
            s.EnvironmentVariables.Remove("QT_PLUGIN_PATH");
            s.EnvironmentVariables.Remove("QT_QPA_PLATFORM_PLUGIN_PATH");
            using(var p=Process.Start(s)) {
                p.WaitForExit();
                if(p.ExitCode!=0 && !check) MessageBox.Show("界面未正常退出。请检查同目录的本机运行库和 Python 环境。\n退出码 "+p.ExitCode,"Jiangtherapee To Foveon",MessageBoxButtons.OK,MessageBoxIcon.Warning);
                return p.ExitCode;
            }
        }catch(Exception e) {
            if(!check) MessageBox.Show(e.Message,"Jiangtherapee To Foveon",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 2;
        }
    }
}
using System;
using System.Text;
using System.IO;
using System.Diagnostics;
using System.Linq;
class JiangtherapeeToFoveon {
    // CRT-compatible quoting including trailing backslashes and non-ASCII paths.
    static string Arg(string value) {
        var b = new StringBuilder("\""); int slashes = 0;
        foreach(char ch in value) {
            if (ch=='\\') {slashes++;continue;}
            if (ch=='"') b.Append('\\',2*slashes+1);
            else b.Append('\\',slashes);
            b.Append(ch);slashes=0;
        }
        return b.Append('\\',2*slashes).Append('"').ToString();
    }
    static int Main(string[] args) {
        Console.OutputEncoding = new UTF8Encoding(false);
        Console.InputEncoding = new UTF8Encoding(false);
        string root=AppDomain.CurrentDomain.BaseDirectory;
        string python=Environment.GetEnvironmentVariable("JTF_PYTHON") ??
            Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"Programs\Python\Python310\python.exe");
        bool menu=args.Length==0 && !Console.IsInputRedirected;
        if (menu) {
            Console.WriteLine("Jiangtherapee-To-Foveon   1.3  |  RAW  →  16-bit Linear DNG");
            Console.WriteLine("把一个原片拖入窗口，按回车。直接回车可看完整参数。");
            string file=(Console.ReadLine()??"").Trim().Trim('"');
            if (file.Length>0) {
                Console.WriteLine("1  DP1 Merrill（默认）    2  只补回明暗    3  柔和    4  增强细节    5  交互调参    6  保留原色");
                string mode=Console.ReadLine();
                string preset=mode=="2"?"restore":mode=="3"?"quiet":mode=="4"?"detail":mode=="6"?"standard":"dp1m";
                Console.WriteLine("解码  1  ADC 完整线性解码（默认）    2  wgpu    3  GRL-S");
                string dec=Console.ReadLine();
                args=new[]{file,"--preset",preset,"--decode",dec=="2"?"wgpu":dec=="3"?"grl-s":"adc"};
                if (mode=="2")args=args.Concat(new[]{"--stage","restore"}).ToArray();
                if (mode=="5")args=args.Concat(new[]{"--tune"}).ToArray();
            }else args=new[]{"--help"};
        }
        int rc=1;
        try {
            var start=new ProcessStartInfo(python,"-B -X utf8 "+Arg(Path.Combine(root,"jtf.py"))+" "+String.Join(" ",args.Select(Arg)));
            start.UseShellExecute=false;
            start.EnvironmentVariables["PYTHONUTF8"]="1";
            start.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            start.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"]="1";
            start.EnvironmentVariables["TEMP"]=start.EnvironmentVariables["TMP"]=@"E:\Temp\bcm18";
            start.EnvironmentVariables["OPENBLAS_NUM_THREADS"]="1";
            using(var p=Process.Start(start)){p.WaitForExit();rc=p.ExitCode;}
        } catch(Exception e) {Console.Error.WriteLine("JTF "+e.Message);}
        if(menu){Console.WriteLine("按回车退出");Console.ReadLine();}
        return rc;
    }
}

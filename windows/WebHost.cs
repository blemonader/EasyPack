using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class WebHost : Form {
    readonly WebView2 web = new WebView2();
    const string Origin = "https://app.local/";
    readonly string dir = AppDomain.CurrentDomain.BaseDirectory;
    Process service;
    HttpClient client;
    string api, token;
    bool closing;
    readonly string[] argsList = Environment.GetCommandLineArgs();
    bool Testing { get { return argsList.Length == 3 && argsList[1] == "--easypack-verify"; } }
    [STAThread] static void Main() {
        Application.EnableVisualStyles();
        Application.Run(new WebHost());
    }
    WebHost() {
        Text = Path.GetFileNameWithoutExtension(Application.ExecutablePath);
        if (Testing) { Opacity=0; ShowInTaskbar=false; Environment.ExitCode=1; }
        string iconFile = Path.Combine(dir,"EasyPackApp.ico");
        if (File.Exists(iconFile)) Icon = new Icon(iconFile);
        StartPosition = FormStartPosition.CenterScreen;
        Size = new Size(Math.Min(1240, Screen.PrimaryScreen.WorkingArea.Width),
                        Math.Min(820, Screen.PrimaryScreen.WorkingArea.Height));
        web.Dock = DockStyle.Fill;
        Controls.Add(web);
        Shown += LoadPage;
        FormClosed += (s,e) => {
            closing = true;
            if (client != null) client.Dispose();
            if (service != null) {
                try {
                    service.StandardInput.Close();
                    if (!service.WaitForExit(15000)) service.Kill();
                } catch (InvalidOperationException) {}
                service.Dispose();
            }
        };
    }
    async Task<string> StartService(string data, bool node) {
        var bytes = new byte[32];
        using(var rng = RandomNumberGenerator.Create()) rng.GetBytes(bytes);
        token = Convert.ToBase64String(bytes);
        var psi = new ProcessStartInfo(Path.Combine(dir,"Service",node ? "node.exe" : "Service.exe"));
        if (node) psi.Arguments = (char)34 + Path.Combine(dir,"Service","service.cjs") + (char)34;
        psi.WorkingDirectory = data;
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.RedirectStandardInput = psi.RedirectStandardOutput = psi.RedirectStandardError = true;
        psi.EnvironmentVariables["EASYPACK_SESSION"] = token;
        psi.EnvironmentVariables["EASYPACK_DATA_DIR"] = data;
        psi.EnvironmentVariables["EASYPACK_DB_PATH"] = Path.Combine(data, "app.sqlite3");
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        var started = new TaskCompletionSource<int>();
        service = new Process { StartInfo = psi };
        string lastError = "";
        service.ErrorDataReceived += (s,e) => {
            if (!String.IsNullOrWhiteSpace(e.Data)) lastError = e.Data;
        };
        service.OutputDataReceived += (s,e) => {
            int port;
            const string prefix = "EASYPACK_READY ";
            if (e.Data == null) started.TrySetResult(0);
            else if (e.Data.StartsWith(prefix) && Int32.TryParse(e.Data.Substring(prefix.Length), out port)
                    && port > 0 && port < 65536) started.TrySetResult(port);
        };
        service.Start();
        service.BeginErrorReadLine();
        service.BeginOutputReadLine();
        if (await Task.WhenAny(started.Task, Task.Delay(210000)) != started.Task)
            throw new Exception("等待后端启动超时。");
        if (started.Task.Result == 0) throw new Exception("后端未启动，请检查依赖和配置。\n" + lastError);
        return "http://127.0.0.1:" + started.Task.Result;
    }

    void StaticFile(Uri uri, CoreWebView2WebResourceRequestedEventArgs args) {
        string www = Path.GetFullPath(Path.Combine(dir, "www")) + Path.DirectorySeparatorChar;
        string path = Uri.UnescapeDataString(uri.AbsolutePath.TrimStart('/')).Replace('/','\\');
        string file = null;
        if (path.IndexOf(':') == -1 && !Path.IsPathRooted(path)) {
            try { file = Path.GetFullPath(Path.Combine(www, path)); }
            catch (ArgumentException) {}
            catch (NotSupportedException) {}
            catch (PathTooLongException) {}
        }
        var env = web.CoreWebView2.Environment;
        if (file == null || !file.StartsWith(www, StringComparison.OrdinalIgnoreCase) ||
                !File.Exists(file)) {
            args.Response = env.CreateWebResourceResponse(new MemoryStream(), 404, "Not Found", "");
            return;
        }
        string mime = System.Web.MimeMapping.GetMimeMapping(file);
        switch (Path.GetExtension(file).ToLowerInvariant()) {
            case ".mjs": case ".js": mime="text/javascript"; break;
            case ".wasm": mime="application/wasm"; break;
            case ".svg": mime="image/svg+xml"; break;
            case ".webp": mime="image/webp"; break;
            case ".woff2": mime="font/woff2"; break;
        }
        args.Response = env.CreateWebResourceResponse(
            File.OpenRead(file), 200, "OK", "Content-Type: " + mime);
    }
    async void Proxy(object sender, CoreWebView2WebResourceRequestedEventArgs args) {
        var req = args.Request;
        if (!req.Uri.StartsWith(Origin, StringComparison.Ordinal)) return;
        var local = new Uri(req.Uri);
        if (local.AbsolutePath != "/api" && !local.AbsolutePath.StartsWith("/api/", StringComparison.Ordinal)) {
            StaticFile(local, args);
            return;
        }
        var deferral = args.GetDeferral();
        try {
            var env = web.CoreWebView2.Environment;
            using(var msg = new HttpRequestMessage(new HttpMethod(req.Method), api + local.PathAndQuery)) {
                if (req.Content != null) {
                    var buffer = new MemoryStream();
                    req.Content.CopyTo(buffer);
                    msg.Content = new ByteArrayContent(buffer.ToArray());
                    if (req.Headers.Contains("Content-Type"))
                        msg.Content.Headers.TryAddWithoutValidation("Content-Type",req.Headers.GetHeader("Content-Type"));
                }
                foreach (string h in new [] {"Accept","Authorization","Accept-Language","X-CSRF-Token"})
                    if (req.Headers.Contains(h)) msg.Headers.TryAddWithoutValidation(h,req.Headers.GetHeader(h));
                if (token != null) msg.Headers.Add("X-EasyPack-Session", token);
                using(var resp = await client.SendAsync(msg)) {
                    var content = await resp.Content.ReadAsByteArrayAsync();
                    string type = resp.Content.Headers.ContentType == null ? "application/octet-stream" :
                                  resp.Content.Headers.ContentType.ToString();
                    string headers = "Content-Type: " + type + "\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff";
                    args.Response = env.CreateWebResourceResponse(new MemoryStream(content),
                        (int)resp.StatusCode, resp.ReasonPhrase ?? "API", headers);
                }
            }
        } catch (Exception) {
            if (!closing) args.Response = web.CoreWebView2.Environment.CreateWebResourceResponse(
                new MemoryStream(Encoding.UTF8.GetBytes("{\"error\":\"Service unavailable\"}")),
                502, "Bad Gateway", "Content-Type: application/json");
        } finally {
            if (!closing) deferral.Complete();
        }
    }

    async void LoadPage(object sender, EventArgs args) {
        try {
            string entry = File.ReadAllText(Path.Combine(dir, "entry.txt")).Trim();
            string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                       "EasyPackApps", Text);
            if (Testing) data = argsList[2];
            Directory.CreateDirectory(data);
            string config = Path.Combine(dir, "api.txt");
            if (File.Exists(config)) {
                api = File.ReadAllText(config).Trim();
                bool embedded = api == "local" || api == "node";
                if (embedded) api = await StartService(data,api == "node");
                else if (!api.StartsWith("https://",StringComparison.OrdinalIgnoreCase))
                    throw new Exception("需要 HTTPS 服务地址。");
                if (closing) return;
                client = new HttpClient(new HttpClientHandler {
                    AllowAutoRedirect = false, UseProxy = !embedded, UseCookies = true,
                    AutomaticDecompression = DecompressionMethods.GZip | DecompressionMethods.Deflate
                });
                client.Timeout = TimeSpan.FromSeconds(45);
            }
            var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(data,"WebView"));
            await web.EnsureCoreWebView2Async(env);
            var core = web.CoreWebView2;
            if (client == null) core.SetVirtualHostNameToFolderMapping("app.local", Path.Combine(dir, "www"),
                CoreWebView2HostResourceAccessKind.DenyCors);
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            if (client != null) {
                core.AddWebResourceRequestedFilter(Origin+"*", CoreWebView2WebResourceContext.All);
                core.WebResourceRequested += Proxy;
            }
            core.NavigationStarting += (s,e) => {
                e.Cancel = !e.Uri.StartsWith(Origin, StringComparison.Ordinal);
            };
            core.NewWindowRequested += (s,e) => {e.Handled = true;};
            if (Testing) core.NavigationCompleted += async (s,e) => {
                await Task.Delay(900);
                if(e.IsSuccess && (service == null || !service.HasExited)) Environment.ExitCode = 0;
                Close();
            };
            core.Navigate(Origin + Uri.EscapeDataString(entry));
        } catch(Exception ex) {
            if (!closing) {
                if (!Testing) MessageBox.Show("应用启动失败。\n" + ex.Message, Text);
                Close();
            }
        }
    }
}

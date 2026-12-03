using System;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.VisualBasic.ApplicationServices;

internal sealed class ArborApp : WindowsFormsApplicationBase
{
    [STAThread]
    private static void Main(string[] args) { new ArborApp().Run(args); }

    private ArborApp()
    {
        IsSingleInstance = true;
        EnableVisualStyles = true;
    }

    protected override void OnCreateMainForm() { MainForm = new Launcher(); }

    protected override void OnStartupNextInstance(StartupNextInstanceEventArgs e)
    {
        base.OnStartupNextInstance(e);
        e.BringToForeground = true;
        ((Launcher)MainForm).OpenBrowser();
    }
}

internal sealed class Launcher : Form
{
    private readonly string folder = AppDomain.CurrentDomain.BaseDirectory;
    private readonly Label status = new Label { AutoSize = true, Text = "Klargjør ArborSynapse …" };
    private readonly Button open = new Button { AutoSize = true, Text = "Åpne i nettleseren", Enabled = false };
    private readonly Button close = new Button { AutoSize = true, Text = "Avslutt" };
    private Process server;
    private bool preparing = true;
    private bool stopping;

    internal Launcher()
    {
        Text = "ArborSynapse";
        Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        AutoSize = true;
        AutoSizeMode = AutoSizeMode.GrowAndShrink;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        var panel = new FlowLayoutPanel { AutoSize = true, FlowDirection = FlowDirection.TopDown, WrapContents = false, Padding = new Padding(16) };
        var buttons = new FlowLayoutPanel { AutoSize = true };
        buttons.Controls.AddRange(new Control[] { open, close });
        panel.Controls.Add(status);
        panel.Controls.Add(buttons);
        Controls.Add(panel);
        open.Click += (s, e) => OpenBrowser();
        close.Click += (s, e) => Close();
        Shown += async (s, e) => await StartApp();
        FormClosing += OnClosing;
    }

    internal void OpenBrowser()
    {
        if (open.Enabled)
            Process.Start(new ProcessStartInfo(open.Tag.ToString()) { UseShellExecute = true });
    }

    private ProcessStartInfo Hidden(string program, string args)
    {
        return new ProcessStartInfo(program, args) {
            WorkingDirectory = folder, CreateNoWindow = true, UseShellExecute = false
        };
    }

    private async Task StartApp()
    {
        try
        {
            // Use the same first-run setup as the command-line launcher.
            var setup = Hidden(Path.Combine(Environment.SystemDirectory, "cmd.exe"), "/d /c ArborSynapse.cmd --prepare");
            using (var process = Process.Start(setup))
            {
                await Task.Run(() => process.WaitForExit());
                if (process.ExitCode != 0)
                    throw new Exception("Kontroller at Python 3.10 eller nyere er installert. Åpne ArborSynapse.cmd for å se installasjonsmeldingen.");
            }
            preparing = false;
            if (stopping) return;
            status.Text = "Starter den lokale serveren …";
            var start = Hidden(Path.Combine(folder, @".venv\Scripts\python.exe"), "run.py --stop-on-input-close");
            start.RedirectStandardInput = true;
            start.RedirectStandardOutput = true;
            server = Process.Start(start);
            var line = await server.StandardOutput.ReadLineAsync();
            if (stopping) return;
            if (line == null || !line.StartsWith("ArborSynapse: http://127.0.0.1:", StringComparison.Ordinal))
                throw new Exception("Serveren kunne ikke starte. Sjekk om porten allerede brukes, eller åpne ArborSynapse.cmd for detaljer.");
            open.Tag = line.Substring("ArborSynapse: ".Length).Trim();
            open.Enabled = true;
            status.Text = "ArborSynapse kjører. Velg Avslutt for å stoppe.";
            OpenBrowser();
            await Task.Run(() => server.WaitForExit());
            if (!stopping)
            {
                open.Enabled = false;
                status.Text = "Den lokale serveren har stoppet.";
            }
        }
        catch (Exception error)
        {
            if (!stopping) { status.Text = "Oppstarten mislyktes."; MessageBox.Show(this, error.Message, Text); }
        }
        finally
        {
            preparing = false;
            if (stopping && !IsDisposed) Close();
        }
    }

    private void OnClosing(object sender, FormClosingEventArgs e)
    {
        stopping = true;
        open.Enabled = false;
        if (preparing)
        {
            e.Cancel = true;
            status.Text = "Avslutter når klargjøringen er ferdig …";
        }
        if (server != null && !server.HasExited)
        {
            server.StandardInput.Close();
        }
    }
}

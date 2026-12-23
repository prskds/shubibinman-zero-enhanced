// Shubibinman.exe: unpacks what it carries (Python, pygame and the port) once, then starts the game.
// The ROM, saved games and music stay in the folder this file is in.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("Shubibinman Zero: Enhanced")]
[assembly: AssemblyProduct("Shubibinman Zero: Enhanced")]
[assembly: AssemblyVersion("VERSION.0")]

static class Launcher
{
    const string Name = "Shubibinman Zero: Enhanced";
    const string Build = "BUILD";  // differs for every build, so that an old copy is never used

    [STAThread]
    static int Main(string[] words)
    {
        string home = AppDomain.CurrentDomain.BaseDirectory;
        string all = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ShubibinmanZeroEnhanced");
        string folder = Path.Combine(all, Build);
        try
        {
            if (!Directory.Exists(folder)) Unpack(all, folder);
            var start = new ProcessStartInfo(Path.Combine(folder, "pythonw.exe"));
            start.Arguments = "\"" + Path.Combine(folder, "game", "run.py") + "\"";
            if (words.Length == 1 && File.Exists(words[0])) words = new[] { "--rom", Path.GetFullPath(words[0]) };  // a ROM dropped on it
            foreach (string word in words) start.Arguments += " \"" + word.Replace("\"", "") + "\"";
            start.WorkingDirectory = home;
            start.UseShellExecute = false;
            start.EnvironmentVariables["SHUBIBINMAN_HOME"] = home.TrimEnd('\\');
            Process.Start(start);
            return 0;
        }
        catch (Exception problem)
        {
            MessageBox.Show("The game could not be started.\n\n" + problem.Message, Name, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }

    static void Unpack(string all, string folder)
    {
        string part = Path.Combine(all, "new-" + Guid.NewGuid().ToString("N"));
        Exception problem = null;
        var note = new Form
        {
            Text = Name, ClientSize = new Size(380, 90), StartPosition = FormStartPosition.CenterScreen,
            FormBorderStyle = FormBorderStyle.FixedDialog, ControlBox = false, BackColor = Color.FromArgb(14, 14, 48),
        };
        note.Controls.Add(new Label
        {
            Text = "Getting ready. This happens only the first time.", ForeColor = Color.White, Dock = DockStyle.Fill,
            TextAlign = ContentAlignment.MiddleCenter, Font = new Font("Segoe UI", 10),
        });
        var work = new Thread(() =>
        {
            try
            {
                Directory.CreateDirectory(part);
                using (Stream stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("game.zip"))
                using (var zip = new ZipArchive(stream, ZipArchiveMode.Read))
                    zip.ExtractToDirectory(part);
                if (!Directory.Exists(folder)) Directory.Move(part, folder);  // whole or not at all
            }
            catch (Exception error) { problem = error; }
            note.BeginInvoke((Action)note.Close);
        });
        note.Shown += (sender, what) => work.Start();
        Application.Run(note);
        work.Join();
        if (problem != null && !Directory.Exists(folder)) throw problem;
    }
}

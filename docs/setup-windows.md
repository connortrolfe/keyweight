# Set up on Windows

For Windows 10 and 11, 64-bit. There's no installer: Keyweight is one file, and it doesn't need administrator rights.

## Install

1. Download `Keyweight-windows-x64.exe` from the [latest release](https://github.com/connortrolfe/keyweight/releases/latest).
2. Move it somewhere it can stay, such as `Documents\Keyweight`.
3. Double-click it. The first time, Windows shows a blue box, **Windows protected your PC**. Click **More info**, then **Run anyway**. If there's no such button, see [Smart App Control](#smart-app-control).
4. The window opens and says **Ready**. Try it in Notepad: hold <kbd>W</kbd>, tap <kbd>`</kbd>, and let go. The w's keep coming until you press <kbd>W</kbd> again.

Next: [how to use it](how-to.md).

### Why Windows warns about it

Windows warns about any program that few people have downloaded and that has no paid signing certificate. Keyweight has none. A virus scanner may also object, because reading and pressing keys is something malware does too. Microsoft Defender finds nothing in the file: every build is scanned before it is published.

You don't have to take that on trust. You can check the download, or [run it from the source](development.md).

### Smart App Control

Some Windows 11 computers have Smart App Control switched on. It blocks programs that have no certificate and that Microsoft doesn't know yet, and [it can't let a single one through](https://support.microsoft.com/en-us/windows/security/threat-malware-protection/smart-app-control-frequently-asked-questions). It's under **Windows Security**, **App & browser control**.

Keyweight's download may not start on such a computer. Switching Smart App Control off would allow it, but that takes the protection away from everything else too, so think about whether it's worth that to you.

### Check the download

Each release lists the SHA-256 of its files in `SHA256SUMS`. In PowerShell, in the folder with the download:

```powershell
Get-FileHash .\Keyweight-windows-x64.exe
```

The files are built by GitHub's own machines from the code in this repository, and GitHub signs a record of that. With the [GitHub CLI](https://cli.github.com) you can confirm that your file is one of them:

```powershell
gh attestation verify .\Keyweight-windows-x64.exe -R connortrolfe/keyweight
```

## Games that run as administrator

Windows hides the keyboard from ordinary programs while a window that runs as administrator is in front. If Keyweight works everywhere except in one game, that is the likely reason. Right-click Keyweight and choose **Run as administrator**.

To have it do that every time: right-click, **Properties**, **Compatibility**, tick **Run this program as an administrator**.

## Start it with Windows

1. Press <kbd>Win</kbd>+<kbd>R</kbd>, type `shell:startup` and press Enter.
2. Right-click the Keyweight file and choose **Copy**. In the folder that opened, right-click and choose **Paste shortcut**.

## Update

Close Keyweight and replace the file with the new one. Your settings stay.

## Remove

Close it and delete the file. To remove the settings too, delete the folder `%APPDATA%\Keyweight`.

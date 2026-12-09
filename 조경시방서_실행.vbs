Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = baseDir
cmd = "pythonw """ & baseDir & "\run_app.py"""
sh.Run cmd, 0, False

' Wrapper para lanzar launcher.ps1 completamente oculto (sin ventana de consola).
' El acceso directo Browser LLM Bridge apunta a: wscript.exe "<ruta>\launcher.vbs"
Dim shell, scriptDir
Set shell = CreateObject("WScript.Shell")
scriptDir = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))
shell.Run "powershell.exe -ExecutionPolicy Bypass -NoProfile -WindowStyle Hidden -File """ & scriptDir & "launcher.ps1""", 0, False

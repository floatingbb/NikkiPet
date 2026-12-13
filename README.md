# 暖暖桌宠 · NikkiPet

Windows 桌面上的换装小伙伴。拖动暖暖可以移动位置，滚轮调整大小，双击打开衣柜，右键打开菜单。支持随机换装、散步、互动台词、专注倒计时和本地提醒。

<img src="assets/rose.png" width="210" alt="内置套装「玫瑰与晨光」">

## 从源码运行

在 Windows 上安装 Python 3.12，将仓库下载并解压到可写目录。在项目根目录打开 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

## 构建 Windows 版

完成上面的依赖安装后运行以下命令。

```powershell
.\.venv\Scripts\python.exe -m pip install "pyinstaller>=6,<7"
.\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onedir --windowed --name NikkiPet --add-data "assets:assets" app.py
```

双击 `dist\NikkiPet\NikkiPet.exe` 启动。请保留整个 NikkiPet 目录。只有打包版的右键菜单提供「开机自启动」，移动程序前请先关闭该选项。

## 备份与更新

个人衣柜、台词设置、提醒和位置保存在运行目录的 `data` 文件夹中。更新或重新打包前先退出程序，把该文件夹备份到构建目录之外，再复制到新版程序旁。仓库只附带内置套装，不含个人数据。

更多操作见[使用说明](使用说明.md)。

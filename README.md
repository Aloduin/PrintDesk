# PrintDesk

Windows 离线指纹扫描件标注与数据集导出工具。支持多页 PDF、手工框选、模板复用、重复扫描配准、SQLite 人员管理和 UUID 样本索引。

## 运行

源码开发使用带 Tcl/Tk 的 Windows x64 CPython 3.11。在项目根目录打开 PowerShell。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe -X utf8 app.py
```

使用便携包时先完整解压，双击 Start.cmd。源码仓库不包含 Python 运行环境。标注、跨批次关联和数据移交见[使用说明](使用说明.txt)。

## 标注和导出

1. 在仓库之外创建数据目录，新建项目并导入 PDF。需要复用人员时选择对应的 SQLite 库。
2. 给同一纸卡的重复扫描设置相同卡号。不同纸卡可关联同一人员，无法确认身份时保留空值。
3. 画框或套用模板，检查位置及指位后确认页面。模板匹配不能证明人员身份。
4. 导出已确认页面，检查 preview、manifest.csv 及 annotations.json。图像文件名为 images/<sample_id>.png。标注快照还包含未确认和跳过页面的信息。

命令行批量导出示例

```powershell
.\.venv\Scripts\python.exe -X utf8 export.py "D:\Data\batch.printdesk" "D:\Data\output"
```

人员、纸卡、扫描页、标注框和批次各有独立 UUID。人员编号只在当前库内有意义。跨批次处理同一人员时复用 subject_id。UUID 不能消除指纹的可识别性。

## 测试和便携版构建

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -X utf8 tools/build_windows.py
```

构建脚本从当前 Python 和基础解释器复制标准库、依赖及许可文件，输出到 dist。请使用干净的标准 Python 安装及虚拟环境，分发前核查压缩包内容。GitHub Actions 在 Windows 上执行测试和便携包启动检查。测试仅使用运行时生成的几何图形。

## 数据边界

仓库仅管理程序、内置模板、测试、文档和构建配置。请勿上传真实扫描件、裁剪图、项目、人员库、导出记录或含敏感信息的日志与截图。备份时关闭程序并保留项目、PDF 和 SQLite 库的相对路径。当前按本地单人操作设计。

参与开发请查看 [CONTRIBUTING.md](CONTRIBUTING.md)。

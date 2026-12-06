# GSMS 用户手册

- [安装与首次启动](#安装与首次启动)
- [启动命令和参数](#启动命令和参数)
- [账号与访问权限](#账号与访问权限)
- [实时监控、录像与日志](#实时监控录像与日志)
- [仪表盘](#仪表盘)
- [标注、数据集与模型训练](#标注数据集与模型训练)
- [数据位置、备份与升级](#数据位置备份与升级)
- [常见问题](#常见问题)

## 安装与首次启动

准备 64 位 Python 3.11、3.12 或 3.13、Git 和现代浏览器。默认安装面向提供 PyTorch 2.7.1 wheel 的系统，包括 Windows x64、Linux x64 / ARM64 和 Apple 芯片 Mac。需要采集实时画面时，将摄像头接到运行 GSMS 的电脑，并允许 Python 访问摄像头。安装需要访问 GitHub、PyPI 和 PyTorch 的软件源，同时为 Python 环境、模型及后续录像预留磁盘空间。[PyTorch 2.7.1 wheel 列表](https://pypi.org/project/torch/2.7.1/#files)

```sh
git clone https://github.com/Sunkenseas/GSMS.git
cd GSMS
python gsms.py install
```

所有命令均在仓库根目录执行。各平台上的 `python` 也可能叫 `python3` 或 `py -3`，按实际命令替换。安装自动准备 `.venv`、YOLOv5 子模块和数据库。以后在同一个目录重新运行安装命令可补齐依赖并应用数据库迁移。

创建管理员时，在用户名提示处直接回车可使用 `admin`。也可以自行输入用户名。密码按提示设置。

```powershell
# Windows PowerShell
& .\.venv\Scripts\python.exe manage.py createsuperuser
```

```sh
# Linux / macOS
./.venv/bin/python manage.py createsuperuser
```

运行 `python gsms.py start`，然后访问 [127.0.0.1:8000](http://127.0.0.1:8000)。登录后进入实时监控。暂时没有摄像头时，仍可使用仪表盘、已有录像、数据集和用户管理。

```mermaid
flowchart LR
    Camera["本机摄像头"] --> Recorder["录像服务"]
    Recorder --> Storage["MP4 录像"]
    Recorder --> Shared["共享内存"]
    Shared --> Web["网页服务与 YOLOv5 识别"]
    Web -->|WebSocket| Browser["浏览器实时画面"]
    Browser -->|设置日志间隔| Web
    Web -->|合并每个间隔的识别类别| Database["SQLite 识别日志"]
    Database --> Dashboard["识别统计"]
```

## 启动命令和参数

用 `python gsms.py --help` 查看子命令。用 `python gsms.py install --help` 和 `python gsms.py start --help` 查看对应参数。

| 命令或参数 | 默认行为 | 用途 |
| --- | --- | --- |
| `install` | 首次安装选择 CPU。再次安装沿用已有的官方 CPU 或 CUDA 版本 | 在仓库内的 `.venv` 安装依赖并迁移数据库 |
| `install --device cpu\|cuda` | 首次安装为 `cpu` | 切换项目中的 PyTorch wheel |
| `install --cuda-version 版本` | `11.8` | 选择 CUDA 11.8、12.6 或 12.8 |
| `install --torch-index-url URL` | 使用所选设备的官方源 | 指定 PyTorch wheel 索引 |
| `start` | 同时启动网页与录像服务 | 两个服务共享一套虚拟环境 |
| `--host IP` | `127.0.0.1` | 指定监听地址，也支持 `localhost` 和 IPv6 |
| `--port PORT` | `8000` | HTTP 和 WebSocket 共用端口 |
| `start --camera-index INDEX` | 沿用网页上次选择的摄像头。首次启动使用索引 `0` | 覆盖本次启动前保存的设备选择 |
| `start --device auto\|cpu\|cuda` | `auto` | 设置识别和训练设备。显式指定 CUDA 时，启动前会验证实际 CUDA 运算 |
| `--web-only` | 关闭 | 仅启动网页服务 |
| `--reload` | 关闭 | 开发时自动重载网页服务，训练期间建议关闭 |
| `check-device --device cuda` | 根据所选设备输出检查结果 | 用项目虚拟环境验证 CUDA 并显示显卡名称和 PyTorch 版本 |

```sh
python gsms.py start --port 8080 --camera-index 1
python gsms.py start --web-only
python gsms.py start --host 192.168.1.20 --port 8080
```

第三条命令中的地址需替换为服务器实际的局域网 IP。其他设备访问该 IP 和端口。若监听 `0.0.0.0` 或 `::`，请在 `GSMS_ALLOWED_HOSTS` 中列出浏览器使用的地址或域名，用逗号分隔。运行终端按 `Ctrl+C` 停止服务。训练任务在独立进程中运行，停止或重载网页前请先等任务结束。

如需分开运行网页和录像服务，分别用 `.venv` 的 Python 执行 `manage.py runserver 127.0.0.1:8000 --noreload` 和 `manage.py run_video_service`。安装和启动日志输出到对应终端。同一仓库同时运行一套录像服务。

### NVIDIA GPU

在装有 NVIDIA 显卡的 Windows 或 Linux 主机上，先停止 GSMS 的网页和录像服务，然后在仓库目录运行以下命令。安装程序会自动将同版本的 CPU wheel 替换为 CUDA wheel，并在项目的 `.venv` 中验证 CUDA 运算。

```sh
python gsms.py install --device cuda
python gsms.py check-device --device cuda
python gsms.py start --device cuda
```

默认安装 PyTorch 2.7.1、torchvision 0.22.1 的 CUDA 11.8 wheel。需要新版 CUDA wheel 时，可运行 `python gsms.py install --device cuda --cuda-version 12.8`，并使用匹配的 NVIDIA 驱动。用 `nvidia-smi` 检查驱动，用 `check-device` 确认当前虚拟环境确实能在 GPU 上运行。显式指定 CUDA 的启动命令会在校验失败时报告错误。[PyTorch wheel 对照](https://pytorch.org/get-started/previous-versions/) · [NVIDIA 驱动兼容性](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html)

默认的 `start --device auto` 在 CUDA 可用时使用第一块可见的 NVIDIA GPU，否则使用 CPU。实时监控在启用识别后显示实际设备。训练使用同一设备设置。想暂时使用 CPU 时可运行 `python gsms.py start --device cpu`。如需改回 CPU wheel，可运行 `python gsms.py install --device cpu`。

### 服务配置

`start` 用于本地或受信任的局域网。需要对公网开放时，应使用正式 ASGI 部署，在入口配置 HTTPS、转发 WebSocket 和提供收集后的静态文件。ASGI 入口为 `gsms_project.asgi:application`。Django 部署检查清单包含适用于部署的设置。[Django 部署检查清单](https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/)

| 环境变量 | 用途 |
| --- | --- |
| `GSMS_ALLOWED_HOSTS` | 补充允许的主机名或地址，用逗号分隔 |
| `GSMS_SECRET_KEY` | 覆盖本地首次运行生成的 Django 签名密钥 |
| `GSMS_DEBUG` | 设为 `0` 关闭调试，正式部署时配合静态文件服务 |
| `GSMS_DEVICE` | 直接运行 ASGI 或 Django 命令时，设置为 `auto`、`cpu` 或 `cuda` |

## 账号与访问权限

1. 用首次安装时创建的管理员登录，打开 **用户管理**。
2. 点击 **生成邀请码**，将邀请码交给注册者。每个邀请码用一次。生成新码时，旧的未使用邀请码会失效。
3. 注册者从首页打开 **注册**，填写用户名、密码和邀请码。注册后返回登录页。
4. 在账号列表中勾选 **停用访问**。该账号再次打开监控页面、请求接口或连接实时画面时会被拒绝。取消勾选后可恢复。超级管理员账号无法在此处停用。
5. 使用导航栏的 **退出** 结束网页会话。管理员忘记密码时，可用虚拟环境中的 `manage.py changepassword 用户名` 重设。

## 实时监控、录像与日志

### 实时画面与提醒

1. 进入 **实时监控**，在 **本机摄像头** 中选择设备，再点击 **切换**。列表来自运行录像服务的电脑。插拔设备后点击 **刷新设备**。对于提供多个采集接口的摄像头，服务会尝试可以读取画面的接口。
2. 首次打开监控时默认选择 `yolov5s.pt`。选择所需模型后，点击 **启用识别**。内置模型的可用类别由对应权重决定，识别结果会在画面上短暂显示边界框。
3. 如需提醒，选择模型支持的 **提醒类别**，勾选 **开启浏览器提醒**。当前页面可见且检测到目标类别时，画面底部显示提示。同一页面连续检测会限制提示频率。

切换会结束当前录像片段，再用新设备继续录制。选择对连接该服务的浏览器生效，正常重启后沿用上次选择。使用 `--web-only` 或摄像头暂不可用时，页面显示 **等待摄像头**。

### 日志输出频率

1. **记录日志** 默认开启，**输出间隔（秒）** 默认为 5 秒，支持 1–300 秒。启用识别后开始记录，设置会保存在当前浏览器。
2. 服务在每个间隔结束时，把这段时间里识别到的所有不同类别合成一条日志。例如输出间隔设为 5 秒，期间先识别出 `person`，随后又识别出 `person` 和 `car`，本次输出为“识别到 car、person”。空窗口跳过。
3. 网页日志和仪表盘读取 SQLite 中的记录。同一类别在一个输出间隔内计一次，多个浏览器同时记录同一画面可能产生重复统计。服务端文件 `logs/detection.log` 也按合并后的条目写入。
4. **下载日志** 导出包含 UTF-8 文本的 ZIP。**清空** 会删除数据库中的识别日志，同时影响仪表盘统计。先下载需要保留的记录。

### 保留时间与下载

正常录制以约五分钟为一个 MP4 片段。片段完成或服务正常停止后可下载。**录像设置** 默认保留 72 小时。录像服务定期清理过期片段，并以约每小时 1 GiB 的预算计算磁盘用量上限。所选保留小时数越低，越容易清理旧片段。

在 **录像管理** 中可按开始日期和结束日期筛选，默认显示保留窗口内可用的录像。可逐段下载，或勾选多段后选择下载或删除。**下载全部** 导出当时仍存在的全部已完成片段。删除会移除对应文件和数据库记录。

## 仪表盘

仪表盘显示 CPU、内存、项目所在磁盘和系统进程情况。安装了 NVIDIA 驱动并能调用 `nvidia-smi` 时，也会显示可读取的 GPU 指标。网页资源使用率对应网页进程。点击 **刷新数据** 可立即更新，系统资源也会定时更新。

**最近 24 小时** 用半小时作为统计间隔。**按月** 用自然日作为统计间隔，可选择历史月份。堆叠柱状图纵轴显示次数，悬停提示显示每类占当前柱总次数的比例。例如该时段共记录 4 次，其中 3 次为 `person`，悬停时显示 `person：75%`。录像列表和统计使用系统配置的 `Asia/Shanghai` 时区，实时日志条目使用浏览器的本地时区。

## 标注、数据集与模型训练

### 在浏览器中标注

1. 打开 **标注与训练**，选择一张 JPG、PNG、BMP 或 WebP 图片。
2. 在画布上拖出目标框，填写类别后点击 **添加标注**。重复操作即可添加多个框。
3. 如需撤回，删除对应标注或点击 **清空当前标注**。核对后点击 **保存标注**。图片会写入训练集，标注按 YOLO 目标检测格式保存。
4. 在不同图片上使用一致的类别拼写。类别编号按数据集中首次保存时的顺序分配。

### 上传、下载和清空数据集

在 **导入数据集** 中选择或拖入完整的数据集文件夹。上传成功后会替换当前数据集。可先点击 **下载数据集** 导出 ZIP，再进行替换或清空。导出包解压后的 `dataset` 目录可重新上传。

```text
dataset/
├── classes.json           # 可由 data.yaml 中的 names 生成
├── images/
│   ├── train/
│   └── val/
└── labels/
    ├── train/
    └── val/
```

图片与同名 `.txt` 标签应分别放在相应的训练或验证目录，每行标签格式是 `类别编号 中心X 中心Y 宽度 高度`，坐标范围为 `0–1`。类别编号从 0 开始连续排列。多类别数据集应提供类别映射，例如 `classes.json` 写作 `{"person": 0, "car": 1}`，或在 `data.yaml` 中用 `names: [person, car]`。未提供映射时，训练将类别 0 显示为 `object`。

### 训练和启用自定义模型

1. 准备训练集和验证集。若只有训练集，至少保存两张已标注图片，GSMS 会选出其中一张做验证，原始文件会保留。
2. 设定训练轮数（1–1000）和数据加载进程（0–8）。首次试跑可选较少轮数，Windows 数据加载异常时可设为 0。
3. 点击 **开始训练**，在页面的训练输出里查看进度。训练期间，数据集编辑和导入会暂停。首次训练时，YOLOv5 可能需要下载用于图表的字体。
4. 训练成功后，在 **模型名称** 输入例如 `warehouse.pt`，再点击 **导入模型库**。如果界面提示同名文件或旧训练结果，请确认导入对象。模型生成于 `customization/exp*/weights/best.pt`，导入会复制到 `model_cache/`。
5. 返回 **实时监控**，重新打开页面加载模型列表，选择刚导入的权重并启用识别。

系统兼容原版 YOLOv5 的目标检测权重。使用手工放入模型库的 `.pt` 前，务必确认权重来源可信。原版 YOLOv5 权重格式与 YOLOv5u 不同。[Ultralytics YOLOv5 文档](https://docs.ultralytics.com/models/yolov5/)

## 数据位置、备份与升级

| 路径 | 用途 |
| --- | --- |
| `db.sqlite3` | 账号、权限、系统设置、录像索引和识别日志 |
| `media/videos/current/` | 正在录制的片段 |
| `media/videos/segments/` | 已完成的 MP4 录像 |
| `model_cache/` | 内置及自定义 YOLOv5 权重 |
| `customization/dataset/` | 图像、YOLO 标签和类别映射 |
| `customization/exp*/` | 模型训练结果 |
| `customization/training.log` | 最近一次训练的控制台输出 |
| `logs/` | 后端识别日志、运行密钥及模型库工具缓存 |
| `.venv/` | 项目虚拟环境，可用安装命令重建 |

备份或迁移前，先等训练结束并停止服务，复制数据库、录像、模型和数据集。录像索引中保存了文件路径。迁移到新目录时，应维持原录像路径，或由管理员在备份后修正数据库中的路径，再核对能否下载。

从旧版升级前请先备份。新版保留原有数据库迁移标识和数据路径。按本文重新运行安装，替换自定义启动脚本中的项目入口为 `gsms_project.asgi:application`。原来的重复基础权重 `weights/yolov5s.pt` 已合并到 `model_cache/yolov5s.pt`。实际运行日志由应用创建，升级时如有要保留的旧日志，请先备份。

## 常见问题

| 现象 | 处理方式 |
| --- | --- |
| 安装命令找不到 Git 或 Python | 检查命令是否加入 PATH，确认所选解释器为支持的 64 位版本 |
| Git 无法初始化 YOLOv5 | 检查 GitHub 访问权限，在 Git 检出目录运行 `git submodule update --init --depth 1`，然后重试安装 |
| 端口被占用 | 改用 `--port 8080` 等空闲端口 |
| 局域网设备无法访问 | 检查监听地址、`GSMS_ALLOWED_HOSTS`、防火墙和端口，并确认浏览器地址正确 |
| 页面一直等待摄像头 | 去掉 `--web-only`，检查主机摄像头权限和设备占用。点击 **刷新设备** 后重新选择。虚拟摄像头还需先在其应用中开启输出 |
| 启用 CUDA 失败 | 看 `python gsms.py check-device --device cuda` 的报错。若当前为 CPU 版，运行 `python gsms.py install --device cuda`。若 CUDA wheel 已安装，检查 NVIDIA 驱动或改用与驱动匹配的 wheel |
| 能查看画面但没有录像 | 等待片段完成或正常停止服务，查看启动终端中的摄像头和写入错误 |
| 识别类别为空或启用识别失败 | 重新选择模型，确认 `model_cache/` 中的文件完整，检查启动终端日志 |
| 按月统计没有数据 | 核对所选月份，在启用识别时勾选 **记录日志** |
| 训练失败或未生成权重 | 查看页面训练输出或 `customization/training.log`，核对图片、标签、类别编号和可用内存 |
| 页面显示访问受限 | 请管理员在 **用户管理** 中恢复该账号的监控访问权限 |

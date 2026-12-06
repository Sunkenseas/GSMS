# GSMS 智能监控系统

在本机运行的视频监控应用。支持实时画面、YOLOv5 目标识别、录像与识别日志管理、图片标注、模型训练及邀请码注册。

## 快速开始

需要 64 位 Python 3.11–3.13 和 Git。把下面的命令放在同一终端运行。若系统的 Python 命令是 `python3`，请把示例中的 `python` 换成 `python3`。

```sh
git clone https://github.com/Sunkenseas/GSMS.git
cd GSMS
python gsms.py install
```

安装程序创建仓库内的 `.venv`，安装 Python 依赖、准备锁定版本的 YOLOv5 源码并初始化 SQLite。用虚拟环境创建第一个管理员账号。

| 系统 | 创建管理员 |
| --- | --- |
| Windows PowerShell | `& .\.venv\Scripts\python.exe manage.py createsuperuser` |
| Linux Bash /  Mac Zsh | `./.venv/bin/python manage.py createsuperuser` |

创建时直接回车即可使用默认用户名 `admin`，密码由你输入。

```sh
python gsms.py start
```

在浏览器打开 [127.0.0.1:8000](http://127.0.0.1:8000)。只想操作网页时，可运行 `python gsms.py start --web-only`。在启动终端按 `Ctrl+C` 停止服务。

使用 NVIDIA GPU 时，运行 `python gsms.py install --device cuda`，再用 `python gsms.py start --device cuda` 启动。

[完整用户手册](docs/USER_GUIDE.md)涵盖启动参数、监控与告警、录像、数据集、模型训练、常见问题及旧版迁移。

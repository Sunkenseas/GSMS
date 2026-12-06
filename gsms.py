"""Install and run GSMS with the project's own Python interpreter."""

import argparse
import ipaddress
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from urllib.parse import urlsplit
import venv


ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
TORCH_INDEX = "https://download.pytorch.org/whl"
CUDA_VARIANTS = {"11.8": "cu118", "12.6": "cu126", "12.8": "cu128"}
DEVICE_CHOICES = ("auto", "cpu", "cuda")


def run(*args):
    subprocess.run(args, cwd=ROOT, check=True)


def installed_torch_variant():
    result = subprocess.check_output(
        [
            PYTHON,
            "-I",
            "-c",
            "from importlib.metadata import distributions; "
            "print(next((d.version.partition('+')[2] for d in distributions() "
            "if d.metadata.get('Name', '').lower() == 'torch'), ''))",
        ],
        cwd=ROOT,
        text=True,
    )
    return result.strip()


def install_torch(pip, options):
    index = options.torch_index_url
    requested = options.device
    variants = {"cpu", *CUDA_VARIANTS.values()}
    if options.cuda_version and requested == "cpu":
        raise ValueError("--cuda-version 需要 CUDA 安装。")
    if options.cuda_version:
        requested = "cuda"
    if index:
        suffix = urlsplit(index).path.rstrip("/").rsplit("/", 1)[-1]
        variant = suffix if suffix in variants else None
        if variant:
            index_device = "cpu" if variant == "cpu" else "cuda"
            if requested and requested != index_device:
                raise ValueError("PyTorch wheel 源与指定的设备类型不匹配。")
            requested = index_device
    else:
        previous = installed_torch_variant()
        version = options.cuda_version or "11.8"
        variant = CUDA_VARIANTS[version] if requested == "cuda" else "cpu"
        if requested is None and previous in variants:
            variant = previous
        index = f"{TORCH_INDEX}/{variant}"
        requested = "cpu" if variant == "cpu" else "cuda"
        if sys.platform == "darwin":
            if requested == "cuda":
                raise ValueError("此 CUDA 安装仅支持 Windows 和 Linux。")
            return "cpu"

    suffix = f"+{variant}" if variant else ""
    reinstall = () if variant else ("--force-reinstall",)
    run(
        *pip,
        "install",
        "--index-url",
        index,
        "--no-deps",
        *reinstall,
        f"torch==2.7.1{suffix}",
        f"torchvision==0.22.1{suffix}",
    )
    return requested


def install(options):
    if sys.version_info[:2] not in {(3, 11), (3, 12), (3, 13)}:
        raise ValueError("请使用 64 位 Python 3.11、3.12 或 3.13。")
    if not (ROOT / "yolov5" / "train.py").is_file():
        run("git", "submodule", "update", "--init", "--depth", "1", "--", "yolov5")
    if not PYTHON.is_file():
        venv.EnvBuilder(with_pip=True).create(ENV)
    pip = (
        PYTHON,
        "-I",
        "-m",
        "pip",
        "--isolated",
        "--require-virtualenv",
        "--no-cache-dir",
    )
    device = install_torch(pip, options)
    run(*pip, "install", "-r", ROOT / "requirements.txt")
    run(*pip, "check")
    if device == "cuda":
        run(PYTHON, "-Es", "-m", "monitoring.compute_device", "cuda")
    run(PYTHON, "-Es", ROOT / "manage.py", "migrate", "--noinput")


def stop_processes(processes):
    for process in processes:
        if process.poll() is None:
            try:
                process.send_signal(
                    signal.CTRL_BREAK_EVENT if os.name == "nt" else signal.SIGTERM
                )
            except OSError:
                process.terminate()
    for process in processes:
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def start(options):
    if not PYTHON.is_file():
        raise ValueError("请先运行 python gsms.py install。")
    address = "[" + options.host + "]" if ":" in options.host else options.host
    commands = [["runserver", f"{address}:{options.port}"]]
    if not options.reload:
        commands[0].append("--noreload")
    if not options.web_only:
        video_command = ["run_video_service"]
        if options.camera_index is not None:
            video_command.extend(["--camera-index", str(options.camera_index)])
        commands.append(video_command)

    env = os.environ.copy()
    env["GSMS_DEVICE"] = options.device
    host = options.host
    if host not in {"0.0.0.0", "::"}:
        env["GSMS_ALLOWED_HOSTS"] = ",".join(
            filter(None, [env.get("GSMS_ALLOWED_HOSTS"), address])
        )
    processes = []
    try:
        if options.device == "cuda":
            run(PYTHON, "-Es", "-m", "monitoring.compute_device", "cuda")
        run(PYTHON, "-Es", ROOT / "manage.py", "migrate", "--check")
        for command in commands:
            processes.append(
                subprocess.Popen(
                    [PYTHON, "-Es", ROOT / "manage.py", *command],
                    cwd=ROOT,
                    env=env,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
                    if os.name == "nt"
                    else 0,
                )
            )
        while True:
            for process in processes:
                code = process.poll()
                if code is not None:
                    return code if code > 0 else 1
            time.sleep(0.25)
    except KeyboardInterrupt:
        return 0
    finally:
        stop_processes(processes)


def bind_host(value):
    try:
        return str(ipaddress.ip_address(value.strip("[]")))
    except ValueError:
        if value == "localhost":
            return value
        raise argparse.ArgumentTypeError("请输入绑定 IP 地址或 localhost。") from None


def port_number(value):
    port = int(value)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("端口必须介于 1 和 65535。")
    return port


def camera_index(value):
    index = int(value)
    if not 0 <= index <= 2**31 - 1:
        raise argparse.ArgumentTypeError("摄像头索引须为非负的 32 位整数。")
    return index


def check_device(options):
    if not PYTHON.is_file():
        raise ValueError("请先运行 python gsms.py install。")
    run(PYTHON, "-Es", "-m", "monitoring.compute_device", options.device)


def main():
    parser = argparse.ArgumentParser(description="GSMS 智能监控系统")
    commands = parser.add_subparsers(dest="command", required=True)
    installer = commands.add_parser("install", help="创建 .venv、安装依赖并迁移数据库")
    installer.add_argument(
        "--device", choices=("cpu", "cuda"), help="选择 PyTorch 版本"
    )
    wheel_options = installer.add_mutually_exclusive_group()
    wheel_options.add_argument(
        "--cuda-version", choices=CUDA_VARIANTS, help="CUDA wheel 版本（默认 11.8）"
    )
    wheel_options.add_argument(
        "--torch-index-url", help="自定义 PyTorch wheel 索引地址"
    )
    installer.set_defaults(handler=install)
    launcher = commands.add_parser("start", help="启动网页与摄像头录制服务")
    launcher.add_argument(
        "--host", type=bind_host, default="127.0.0.1", help="监听地址（默认 127.0.0.1）"
    )
    launcher.add_argument(
        "--port",
        type=port_number,
        default=8000,
        help="HTTP 和 WebSocket 端口（默认 8000）",
    )
    launcher.add_argument(
        "--camera-index",
        type=camera_index,
        help="覆盖上次选择的摄像头索引（首次启动默认为 0）",
    )
    launcher.add_argument("--web-only", action="store_true", help="仅启动网页")
    launcher.add_argument("--reload", action="store_true", help="在网页代码变更时重载")
    launcher.add_argument(
        "--device",
        choices=DEVICE_CHOICES,
        default="auto",
        help="识别和训练设备（默认 auto）",
    )
    launcher.set_defaults(handler=start)
    checker = commands.add_parser("check-device", help="显示设备或实际测试 CUDA 运算")
    checker.add_argument("--device", choices=DEVICE_CHOICES, default="auto")
    checker.set_defaults(handler=check_device)
    options = parser.parse_args()
    try:
        return options.handler(options)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

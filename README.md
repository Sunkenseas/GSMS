# 通用智能监控系统原型

- **智能监控与识别**
  - 支持实时视频监控及多目标多类别物体识别
  - 集成报警系统，当选定模型检测到目标时自动触发告警
- **总控管理**
  - 提供视频存储时长/识别模型/日志开关等全局配置选项
  - 支持用户权限分级管理系统，含注册/登录功能
- **数据管理系统**
  - 视频管理：支持多选/下载/删除存储视频
  - 日志管理：实时识别日志支持下载与清空操作
- **模型训练平台**
  - 提供可视化标注系统支持多目标标注
  - 支持训练参数设定、过程实时监控及模型导出
  - 配套数据库管理：上传/下载/清空训练数据集
- **数据分析仪表盘**
  - 可视化展示物体识别频次堆叠柱状图（日/月维度）
  - 实时显示系统资源使用情况监控图表
- **扩展功能**
  - 采用模块化架构，支持功能组件灵活扩展
  - 全系统实现数据加密传输与存储保障安全性

- 本地化部署

``` shell
# 克隆本仓库 & 安装依赖
git clone https://github.com/Sunkenseas/GSMS.git
cd GSMS
pip install -r reqirements.txt

# 启动项目(推荐分两个screen/终端窗口)
# 视频流处理进程
python manage.py runvideoservice
# 服务端进程
python manage.py runserver_plus
# 也可以只使用以下一条语句
./start.sh

# 创建第一个用户(超管)
python manage.py createsuperuser

#之后便可在浏览器访问 ip:8000 进入该系统
```

如需使用GPU，则将`reqirements.txt`中的

```txt
torch==2.3.1
torchvision==0.18.1
opencv-python==4.8.0.74
```

修改为

``` txt
torch==2.3.1+cu118
torchaudio==2.3.1+cu118
torchvision==0.18.1+cu118
```


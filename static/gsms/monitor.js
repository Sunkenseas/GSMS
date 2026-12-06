"use strict";

const statusChip = byId("stream-status");
const image = byId("video-feed");
const placeholder = byId("stream-placeholder");
const cameraForm = byId("camera-form");
const cameraSelect = byId("camera-select");
const cameraSwitch = byId("switch-camera");
const cameraRefresh = byId("refresh-cameras");
const model = byId("model");
const alertClass = byId("alert-class");
const logEnabled = byId("log-enabled");
const logInterval = byId("log-interval");
const alertEnabled = byId("alert-enabled");
const toggle = byId("toggle-detection");
const log = byId("detection-log");
const cameraAlert = byId("camera-alert");
const deviceLabel = byId("compute-device");
let socket;
let online = false;
let detecting = false;
let pending = false;
let selectedCamera = "";
let activeCamera = "";
let activeCameraOnline = false;
let cameraRequest = false;
let switching = false;
let lastAlert = 0;
let alertTimer;
let saved = {};
try { saved = JSON.parse(localStorage.getItem("monitorSettings")) || {}; } catch { /* invalid prior settings */ }
logEnabled.checked = typeof saved.logEnabled === "boolean" ? saved.logEnabled : logEnabled.defaultChecked;
let intervalSeconds = Number.isInteger(saved.logInterval) && saved.logInterval >= 1 && saved.logInterval <= 300
    ? saved.logInterval : Number(logInterval.defaultValue);
logInterval.value = intervalSeconds;
alertEnabled.checked = Boolean(saved.alertEnabled);

function saveSettings() {
    localStorage.setItem("monitorSettings", JSON.stringify({
        modelName: model.value || saved.modelName || model.dataset.defaultModel, alertClass: alertClass.value,
        logEnabled: logEnabled.checked, logInterval: intervalSeconds, alertEnabled: alertEnabled.checked,
    }));
}

function updateCameraControls() {
    cameraSelect.disabled = cameraRequest || !selectedCamera;
    cameraRefresh.disabled = cameraRequest;
    cameraSwitch.disabled = cameraRequest || !cameraSelect.value || cameraSelect.value === selectedCamera ||
        cameraSelect.selectedOptions[0]?.disabled;
}

function populateCameras(data) {
    selectedCamera = data.selected;
    cameraSelect.replaceChildren(...data.cameras.map((camera) => {
        const option = new Option(camera.name, camera.id);
        option.disabled = !camera.available;
        return option;
    }));
    cameraSelect.value = selectedCamera;
    updateCameraControls();
}

async function loadCameras() {
    if (cameraRequest) return;
    cameraRequest = true;
    updateCameraControls();
    try {
        const previous = selectedCamera;
        populateCameras(await requestJSON(cameraForm.dataset.endpoint));
        if (switching && selectedCamera !== previous) {
            switching = false;
            showCameraStatus(activeCameraOnline);
        }
        if (!switching) feedback("camera-feedback", "");
    } catch (error) {
        feedback("camera-feedback", error.message, true);
    } finally {
        cameraRequest = false;
        updateCameraControls();
    }
}

cameraForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (cameraSwitch.disabled) return;
    cameraRequest = true;
    updateCameraControls();
    try {
        const data = await requestJSON(cameraForm.dataset.endpoint, {
            method: "POST", body: {camera_id: cameraSelect.value},
        });
        populateCameras(data);
        switching = activeCamera !== selectedCamera || !online;
        feedback("camera-feedback", switching ? "等待录像服务切换摄像头…" : "摄像头已切换。");
        if (switching) streamStatus("正在切换", "正在打开所选摄像头。");
    } catch (error) {
        feedback("camera-feedback", error.message, true);
    } finally {
        cameraRequest = false;
        updateCameraControls();
    }
});
cameraSelect.addEventListener("change", updateCameraControls);
cameraRefresh.addEventListener("click", loadCameras);

function updateToggle() {
    toggle.disabled = !online || !model.value || pending;
    toggle.textContent = detecting ? "关闭识别" : "启用识别";
    toggle.setAttribute("aria-pressed", detecting);
}

function streamStatus(label, detail, live = false) {
    online = live;
    statusChip.dataset.online = live;
    statusChip.lastElementChild.textContent = label;
    if (!live) {
        image.hidden = true;
        image.removeAttribute("src");
        placeholder.hidden = false;
    }
    placeholder.lastElementChild.textContent = detail;
    updateToggle();
}

function showCameraStatus(live) {
    streamStatus(
        live ? "摄像头在线" : "等待摄像头",
        live ? "正在读取实时画面" : "未读取到画面。检查摄像头和录像服务。",
        live,
    );
}

function showAlert(message) {
    cameraAlert.textContent = message;
    cameraAlert.hidden = false;
    clearTimeout(alertTimer);
    alertTimer = setTimeout(() => { cameraAlert.hidden = true; }, 5500);
}

function appendLog(message, timestamp) {
    const line = document.createElement("li");
    const time = document.createElement("time");
    const date = new Date(timestamp);
    time.dateTime = date.toISOString();
    time.textContent = date.toLocaleString("zh-CN", {hour12: false});
    line.append(time, document.createTextNode(message));
    if (log.firstChild?.classList.contains("muted")) log.replaceChildren();
    log.prepend(line);
    if (log.children.length > 100) log.lastElementChild.remove();
}

async function loadLogs() {
    try {
        const {logs} = await requestJSON("/api/logs/");
        log.replaceChildren();
        if (!logs.length) log.innerHTML = '<li class="muted">暂无识别日志</li>';
        for (const entry of logs.slice(0, 100).reverse()) appendLog(entry.message, entry.timestamp);
    } catch (error) {
        feedback("log-feedback", error.message, true);
    }
}

async function loadClasses(preferred = "") {
    const name = model.value;
    alertClass.disabled = true;
    alertClass.replaceChildren(new Option("选择类别", ""));
    if (!name) return;
    try {
        const {classes} = await requestJSON("/api/model/classes/?" + new URLSearchParams({model: name}));
        if (model.value !== name) return;
        alertClass.append(...classes.map((label) => new Option(label, label)));
        if (classes.includes(preferred)) alertClass.value = preferred;
        alertClass.disabled = false;
    } catch (error) {
        if (model.value === name) showAlert(error.message);
    }
}

async function loadModels() {
    try {
        const {models} = await requestJSON("/api/model/classes/");
        model.replaceChildren(...models.map((name) => new Option(name, name)));
        if (!models.length) model.append(new Option("模型库为空", ""));
        else if (models.includes(saved.modelName)) model.value = saved.modelName;
        else if (models.includes(model.dataset.defaultModel)) model.value = model.dataset.defaultModel;
        updateToggle();
        await loadClasses(saved.alertClass);
    } catch (error) {
        model.replaceChildren(new Option("无法加载模型库", ""));
        showAlert(error.message);
    }
}

function requestDetection(value) {
    if (socket?.readyState !== WebSocket.OPEN) return;
    pending = true;
    updateToggle();
    socket.send(JSON.stringify({type: "detection_mode", value, model: model.value}));
}

function syncLogSettings() {
    if (socket?.readyState !== WebSocket.OPEN) return;
    socket.send(JSON.stringify({
        type: "log_config", enabled: logEnabled.checked, interval_seconds: intervalSeconds,
    }));
}

function acceptLogInterval() {
    if (!logInterval.checkValidity()) {
        logInterval.reportValidity();
        logInterval.value = intervalSeconds;
        return;
    }
    intervalSeconds = logInterval.valueAsNumber;
    saveSettings();
    syncLogSettings();
}

function connect() {
    const base = location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(base + "//" + location.host + "/ws/video/");
    socket.addEventListener("open", syncLogSettings);
    socket.addEventListener("message", ({data: raw}) => {
        const record = JSON.parse(raw);
        if (record.type === "camera_status") {
            activeCamera = record.camera_id;
            activeCameraOnline = record.online;
            if (switching) {
                if (activeCamera !== selectedCamera) {
                    if (activeCamera) loadCameras();
                    return;
                }
                if (record.online) {
                    switching = false;
                    feedback("camera-feedback", "摄像头已切换。");
                } else {
                    feedback("camera-feedback", "等待所选摄像头出画面，请检查连接和权限。");
                }
            } else if (activeCamera && selectedCamera && activeCamera !== selectedCamera) {
                loadCameras();
            }
            showCameraStatus(record.online);
        } else if (record.type === "video_frame") {
            if (switching) return;
            image.src = "data:image/jpeg;base64," + record.frame;
            image.hidden = false;
            placeholder.hidden = true;
        } else if (record.type === "detection_mode" || record.type === "detection_error") {
            pending = false;
            detecting = record.enabled === true;
            deviceLabel.hidden = !record.device;
            if (record.device) deviceLabel.textContent = "识别设备 " +
                (record.device.startsWith("cuda:") ? "CUDA GPU " + record.device.split(":")[1] : "CPU");
            updateToggle();
            if (record.message) showAlert(record.message);
        } else if (record.type === "detection_log") {
            appendLog(record.message, record.timestamp);
        } else if (record.type === "log_error") {
            feedback("log-feedback", "本次识别日志保存失败。", true);
        } else if (record.type === "detections") {
            const timestamp = Date.now();
            if (!document.hidden && alertEnabled.checked && record.classes.includes(alertClass.value) && timestamp - lastAlert >= 6000) {
                lastAlert = timestamp;
                showAlert("检测到 " + alertClass.value);
            }
        }
    });
    socket.addEventListener("close", () => {
        detecting = pending = false;
        activeCameraOnline = false;
        deviceLabel.hidden = true;
        streamStatus("连接中断", "视频连接已断开，正在重连。");
        setTimeout(connect, 5000);
    });
}
toggle.addEventListener("click", () => requestDetection(!detecting));
model.addEventListener("change", () => {
    if (detecting || pending) requestDetection(false);
    loadClasses();
    saveSettings();
});
for (const control of [alertClass, alertEnabled]) control.addEventListener("change", saveSettings);
logEnabled.addEventListener("change", () => { saveSettings(); syncLogSettings(); });
logInterval.addEventListener("change", acceptLogInterval);
logInterval.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        acceptLogInterval();
    }
});

byId("clear-log").addEventListener("click", async () => {
    if (!confirm("清空所有识别日志？仪表盘的检测统计也会更新。")) return;
    try {
        await requestJSON("/api/logs/clear/", {method: "POST"});
        await loadLogs();
        feedback("log-feedback", "识别日志已清空。");
    } catch (error) {
        feedback("log-feedback", error.message, true);
    }
});
byId("retention-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
        await requestJSON("/api/config/retention_hours/set/", {
            method: "POST", body: {key: "retention_hours", value: Number(byId("retention-hours").value)},
        });
        feedback("retention-feedback", "保留时间已保存。");
    } catch (error) {
        feedback("retention-feedback", error.message, true);
    }
});
requestJSON("/api/config/retention_hours/?key=retention_hours")
    .then((data) => { byId("retention-hours").value = data.value ?? 72; })
    .catch((error) => feedback("retention-feedback", error.message, true));
loadModels();
loadCameras();
loadLogs();
connect();

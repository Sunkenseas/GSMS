"use strict";

const canvas = byId("annotation-canvas");
const context = canvas.getContext("2d");
const trainingOutput = byId("training-output");
let picture;
let imageFile;
let anchor;
let box;
let annotations = [];
let busy = false;

function draw() {
    if (!picture) return;
    context.drawImage(picture, 0, 0);
    context.lineWidth = Math.max(2, canvas.width / 300);
    context.strokeStyle = "#35e1a3";
    for (const region of [...annotations.map(({region}) => region), box].filter(Boolean)) {
        context.strokeRect(region.x, region.y, region.width, region.height);
    }
}

function point(event) {
    const bounds = canvas.getBoundingClientRect();
    const x = (event.clientX - bounds.left) * canvas.width / bounds.width;
    const y = (event.clientY - bounds.top) * canvas.height / bounds.height;
    return {x: Math.max(0, Math.min(canvas.width, x)), y: Math.max(0, Math.min(canvas.height, y))};
}

function updateAnnotations() {
    const list = byId("annotation-list");
    list.replaceChildren();
    for (const [index, item] of annotations.entries()) {
        const row = document.createElement("li");
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "button secondary compact";
        remove.textContent = "删除";
        remove.addEventListener("click", () => {
            annotations.splice(index, 1);
            updateAnnotations();
        });
        row.append(document.createTextNode(item.label), remove);
        list.append(row);
    }
    byId("save-annotations").disabled = busy || !annotations.length;
    byId("clear-annotations").disabled = !annotations.length;
    byId("add-annotation").disabled = !box || !!anchor;
    draw();
}

byId("image-upload").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    const url = URL.createObjectURL(file);
    const next = new Image();
    try {
        next.src = url;
        await next.decode();
        if (event.target.files[0] !== file) return;
        picture = next;
        imageFile = file;
        annotations = [];
        anchor = box = null;
        canvas.width = next.naturalWidth;
        canvas.height = next.naturalHeight;
        canvas.hidden = false;
        byId("canvas-placeholder").hidden = true;
        feedback("annotation-feedback");
        updateAnnotations();
    } catch {
        feedback("annotation-feedback", "无法读取所选图片。", true);
    } finally {
        URL.revokeObjectURL(url);
    }
});
canvas.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || anchor) return;
    canvas.setPointerCapture(event.pointerId);
    anchor = point(event);
    box = null;
    updateAnnotations();
});
canvas.addEventListener("pointermove", (event) => {
    if (!anchor || !canvas.hasPointerCapture(event.pointerId)) return;
    const end = point(event);
    box = {x: Math.min(anchor.x, end.x), y: Math.min(anchor.y, end.y),
        width: Math.abs(anchor.x - end.x), height: Math.abs(anchor.y - end.y)};
    draw();
});
canvas.addEventListener("pointerup", (event) => {
    if (!canvas.hasPointerCapture(event.pointerId)) return;
    anchor = null;
    if (box && (box.width < 2 || box.height < 2)) box = null;
    updateAnnotations();
});
canvas.addEventListener("pointercancel", () => { anchor = box = null; updateAnnotations(); });
byId("cancel-box").addEventListener("click", () => { anchor = box = null; updateAnnotations(); });
byId("annotation-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const name = byId("class-name").value.trim();
    if (!box || !name) return;
    annotations.push({label: name, region: box});
    box = null;
    updateAnnotations();
});
byId("clear-annotations").addEventListener("click", () => {
    annotations = [];
    anchor = box = null;
    updateAnnotations();
});

async function updateCount() {
    try {
        const data = await requestJSON("/api/annotation/count/");
        byId("image-count").textContent = "训练图片 " + data.count;
    } catch (error) {
        feedback("annotation-feedback", error.message, true);
    }
}

byId("save-annotations").addEventListener("click", async () => {
    const body = new FormData();
    const submittedImage = imageFile;
    const submittedAnnotations = annotations;
    body.append("image", submittedImage);
    body.append("annotations", JSON.stringify(annotations.map(({label, region}) => ({
        class: label,
        bbox: {
            x: (region.x + region.width / 2) / canvas.width,
            y: (region.y + region.height / 2) / canvas.height,
            w: region.width / canvas.width, h: region.height / canvas.height,
        },
    }))));
    busy = true;
    updateAnnotations();
    try {
        const data = await requestJSON("/api/annotation/save-multiple/", {method: "POST", body});
        if (imageFile === submittedImage && annotations === submittedAnnotations) annotations = [];
        feedback("annotation-feedback", data.message);
        updateCount();
    } catch (error) {
        feedback("annotation-feedback", error.message, true);
    } finally {
        busy = false;
        updateAnnotations();
    }
});

async function uploadDataset(entries) {
    if (!entries.length || !confirm("上传后会替换现有数据集。继续上传？")) return;
    const body = new FormData();
    for (const {file, path} of entries) {
        body.append("files", file);
        body.append("relative_paths", path);
    }
    feedback("dataset-feedback", "正在上传数据集…");
    try {
        const data = await requestJSON("/api/dataset/upload/", {method: "POST", body});
        feedback("dataset-feedback", data.message);
        updateCount();
    } catch (error) {
        feedback("dataset-feedback", error.message, true);
    }
}

const folder = byId("dataset-folder");
folder.addEventListener("change", () => {
    uploadDataset([...folder.files].map((file) => ({file, path: file.webkitRelativePath})));
    folder.value = "";
});
const dropZone = byId("dataset-drop");
dropZone.addEventListener("dragover", (event) => { event.preventDefault(); dropZone.classList.add("dragover"); });
dropZone.addEventListener("dragleave", () => dropZone.classList.remove("dragover"));

async function readEntry(entry) {
    if (entry.isFile) {
        const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
        return [{file, path: entry.fullPath.slice(1)}];
    }
    const reader = entry.createReader();
    const files = [];
    while (true) {
        const batch = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
        if (!batch.length) return files;
        for (const child of batch) files.push(...await readEntry(child));
    }
}

dropZone.addEventListener("drop", async (event) => {
    event.preventDefault();
    dropZone.classList.remove("dragover");
    const directories = [...event.dataTransfer.items].map((item) => item.webkitGetAsEntry?.()).filter((item) => item?.isDirectory);
    if (directories.length !== 1) {
        feedback("dataset-feedback", "请拖入一个完整的数据集文件夹。", true);
        return;
    }
    try {
        await uploadDataset(await readEntry(directories[0]));
    } catch (error) {
        feedback("dataset-feedback", error.message, true);
    }
});
byId("clear-dataset").addEventListener("click", async () => {
    if (!confirm("清空现有数据集？已保存的标注和上传图片都会被删除。")) return;
    try {
        const data = await requestJSON("/api/dataset/clear/", {method: "POST"});
        feedback("dataset-feedback", data.message);
        updateCount();
    } catch (error) {
        feedback("dataset-feedback", error.message, true);
    }
});

async function loadTraining() {
    try {
        const data = await requestJSON("/api/training/status/");
        const labels = {not_started: "尚未开始", running: "训练中", completed: "已完成", error: "需查看日志"};
        byId("training-status").textContent = labels[data.status] || data.status;
        byId("training-status").dataset.online = data.status === "running";
        byId("start-training").disabled = data.status === "running";
        byId("clear-output").disabled = data.status === "running";
        byId("import-button").disabled = data.status === "running";
        const output = data.raw_output.trim() || "等待训练输出";
        if (output !== trainingOutput.textContent) {
            const follow = trainingOutput.scrollHeight - trainingOutput.scrollTop - trainingOutput.clientHeight < 35;
            trainingOutput.textContent = output;
            if (follow) trainingOutput.scrollTop = trainingOutput.scrollHeight;
        }
    } catch (error) {
        feedback("training-feedback", error.message, true);
    }
}

byId("training-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    byId("start-training").disabled = true;
    try {
        const data = await requestJSON("/api/training/start/", {method: "POST", body: new FormData(event.target)});
        feedback("training-feedback", data.message);
    } catch (error) {
        feedback("training-feedback", error.message, true);
    }
    await loadTraining();
});
byId("clear-output").addEventListener("click", async () => {
    try {
        await requestJSON("/api/training/clear-log/", {method: "POST"});
        await loadTraining();
    } catch (error) {
        feedback("training-feedback", error.message, true);
    }
});
byId("import-model").addEventListener("submit", async (event) => {
    event.preventDefault();
    const body = {model_name: new FormData(event.target).get("model_name")};
    try {
        let result = await requestJSON("/api/model/import/", {method: "POST", body});
        if (result.needs_confirmation) {
            if (!confirm(result.message)) return;
            result = await requestJSON("/api/model/import/", {method: "POST", body: {...body, confirmed: true}});
        }
        feedback("training-feedback", result.message);
    } catch (error) {
        feedback("training-feedback", error.message, true);
    }
});
updateCount();
loadTraining();
setInterval(loadTraining, 2500);

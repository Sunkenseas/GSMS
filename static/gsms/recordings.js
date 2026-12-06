"use strict";

const list = byId("recordings");
const all = byId("select-all");
const filter = byId("date-filter");
const download = byId("download-selected");
const remove = byId("delete-selected");

function selected() {
    return [...list.querySelectorAll("input:checked")].map((box) => Number(box.value));
}

function updateSelection() {
    const total = list.querySelectorAll("input").length;
    const count = selected().length;
    download.disabled = remove.disabled = count === 0;
    all.checked = total > 0 && count === total;
    all.indeterminate = count > 0 && count < total;
    all.disabled = total === 0;
}

async function loadRecordings() {
    const params = new URLSearchParams(new FormData(filter));
    feedback("recordings-feedback");
    try {
        const {videos} = await requestJSON("/videos/?" + params);
        list.replaceChildren();
        for (const video of videos) {
            const row = list.insertRow();
            const checkbox = document.createElement("input");
            checkbox.type = "checkbox";
            checkbox.value = video.id;
            checkbox.setAttribute("aria-label", "选择 " + video.start_time + " 的录像");
            row.insertCell().append(checkbox);
            for (const property of ["start_time", "end_time", "duration", "size", "status"]) {
                row.insertCell().textContent = video[property];
            }
            const link = document.createElement("a");
            link.href = "/videos/" + video.id + "/download/";
            link.textContent = "下载";
            row.insertCell().append(link);
        }
        if (!videos.length) list.innerHTML = '<tr><td colspan="7" class="table-empty">当前范围内没有已完成的录像</td></tr>';
    } catch (error) {
        list.innerHTML = '<tr><td colspan="7" class="table-empty">无法读取录像列表</td></tr>';
        feedback("recordings-feedback", error.message, true);
    }
    updateSelection();
}

filter.addEventListener("submit", (event) => {
    event.preventDefault();
    loadRecordings();
});
filter.addEventListener("reset", () => setTimeout(loadRecordings));
all.addEventListener("change", () => {
    for (const box of list.querySelectorAll("input")) box.checked = all.checked;
    updateSelection();
});
list.addEventListener("change", updateSelection);
download.addEventListener("click", () => {
    location.href = "/videos/download-selected/?" + new URLSearchParams({ids: selected().join(",")});
});
remove.addEventListener("click", async () => {
    const ids = selected();
    if (!confirm("删除所选 " + ids.length + " 段录像？")) return;
    try {
        const result = await requestJSON("/videos/delete-selected/", {method: "POST", body: {ids}});
        await loadRecordings();
        feedback("recordings-feedback", result.message || "所选录像已删除。");
    } catch (error) {
        feedback("recordings-feedback", error.message, true);
    }
});
loadRecordings();

"use strict";

const monthFilter = byId("month-filter");
const month = byId("chart-month");
const now = new Date();
month.value = now.getFullYear() + "-" + String(now.getMonth() + 1).padStart(2, "0");
let period = "day";
let chart;
let chartRequest = 0;
const colors = ["#006c54", "#378f78", "#6aaa64", "#b77933", "#526e9c", "#8d628b", "#62754a", "#b8665d"];
const chartPercent = new Intl.NumberFormat("zh-CN", {style: "percent", maximumFractionDigits: 1});

function detectionShare(item) {
    const total = item.chart.data.datasets.reduce(
        (sum, dataset) => sum + dataset.data[item.dataIndex], 0
    );
    return item.dataset.label + "：" + chartPercent.format(total ? item.parsed.y / total : 0);
}

function percent(value) { return value.toFixed(1) + "%"; }

function mebibytes(bytes) { return (bytes / 1048576).toFixed(1) + " MiB"; }

async function loadSystem() {
    try {
        const data = await requestJSON("/api/stats/system/");
        for (const key of ["cpu", "memory", "disk"]) {
            byId(key).textContent = percent(data[key + "_percent"]);
            byId(key + "-progress").value = data[key + "_percent"];
        }
        byId("app-cpu").textContent = "网页进程 " + percent(data.app_cpu_percent);
        byId("app-memory").textContent = "网页进程 " + data.app_memory_mb + " MB";
        byId("app-disk").textContent = "网页进程读 " + mebibytes(data.app_io_stats.read_bytes) +
            " · 写 " + mebibytes(data.app_io_stats.write_bytes);
        byId("processes").textContent = data.process_count;
        byId("app-processes").textContent = "网页进程 " + data.app_threads + " 线程 · " +
            data.app_children + " 子进程 · " + data.app_connections + " 个网络连接";
        const gpu = byId("gpu-metrics");
        gpu.replaceChildren();
        for (const card of data.gpu_stats) {
            const section = document.createElement("section");
            section.className = "panel metric";
            const title = document.createElement("h2");
            title.textContent = card.name;
            const value = document.createElement("strong");
            value.textContent = percent(card.load);
            const memory = document.createElement("p");
            memory.textContent = "显存 " + card.memory_used + " / " + card.memory_total + " MiB";
            section.append(title, value, memory);
            gpu.append(section);
        }
        gpu.hidden = data.gpu_stats.length === 0;
        feedback("metrics-feedback");
    } catch (error) {
        feedback("metrics-feedback", error.message, true);
    }
}

function updateChart(data) {
    if (!chart) {
        chart = new Chart(byId("detections-chart"), {
            type: "bar",
            data: {labels: [], datasets: []},
            options: {
                responsive: true, maintainAspectRatio: false, animation: false,
                interaction: {mode: "index", intersect: false},
                scales: {
                    x: {stacked: true, ticks: {maxTicksLimit: 12, color: "#52675e"}, grid: {display: false}},
                    y: {stacked: true, beginAtZero: true, ticks: {precision: 0, color: "#52675e"}, grid: {color: "#e6eee9"}},
                },
                plugins: {
                    legend: {position: "bottom", labels: {usePointStyle: true, color: "#182b24"}},
                    tooltip: {
                        filter: (item) => item.parsed.y > 0,
                        callbacks: {
                            title: (items) => items.length ? items[0].label + " · 本时段占比" : "",
                            label: detectionShare,
                        },
                    },
                },
            },
        });
    }
    chart.data.labels = data.time_series.map((row) => row.time || row.date);
    chart.data.datasets = data.labels.map((label, index) => ({
        label, backgroundColor: colors[index % colors.length],
        data: data.time_series.map((row) => Object.hasOwn(row.counts, label) ? row.counts[label] : 0),
    }));
    chart.update();
}

async function loadChart() {
    const version = ++chartRequest;
    const params = new URLSearchParams({period});
    if (period === "month" && month.value) {
        const [year, selectedMonth] = month.value.split("-");
        params.set("year", year);
        params.set("month", selectedMonth);
    }
    try {
        const data = await requestJSON("/api/stats/detection/?" + params);
        if (version !== chartRequest) return;
        updateChart(data);
        feedback("chart-feedback", data.labels.length ? "" : "该时段没有识别记录。");
    } catch (error) {
        if (version === chartRequest) feedback("chart-feedback", error.message, true);
    }
}
for (const range of ["day", "month"]) {
    byId("period-" + range).addEventListener("click", () => {
        period = range;
        byId("period-day").setAttribute("aria-pressed", range === "day");
        byId("period-month").setAttribute("aria-pressed", range === "month");
        monthFilter.hidden = range !== "month";
        loadChart();
    });
}
monthFilter.addEventListener("submit", (event) => { event.preventDefault(); loadChart(); });
byId("refresh-stats").addEventListener("click", () => { loadSystem(); loadChart(); });
setInterval(loadSystem, 30000);
loadSystem();
loadChart();

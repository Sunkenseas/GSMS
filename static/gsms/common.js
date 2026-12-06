"use strict";

const byId = (id) => document.getElementById(id);

function feedback(id, message = "", error = false) {
    const node = byId(id);
    node.textContent = message;
    node.dataset.error = error;
}

async function requestJSON(url, options = {}) {
    const headers = new Headers(options.headers);
    if (options.method && options.method !== "GET") {
        const csrfToken = document.querySelector("input[name=csrfmiddlewaretoken]");
        if (csrfToken) headers.set("X-CSRFToken", csrfToken.value);
        if (options.body && !(options.body instanceof FormData)) {
            headers.set("Content-Type", "application/json");
            options = {...options, body: JSON.stringify(options.body)};
        }
    }
    const response = await fetch(url, {...options, headers});
    if (!response.headers.get("content-type")?.includes("application/json")) {
        throw new Error(response.status === 403 ? "当前操作没有权限，或登录已过期。" : "请求失败，请刷新页面重试。");
    }
    const data = await response.json();
    if (!response.ok || (data.success === false && !data.needs_confirmation)) {
        throw new Error(data.error || "请求失败，请稍后重试。");
    }
    return data;
}

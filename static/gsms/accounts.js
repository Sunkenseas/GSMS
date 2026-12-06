"use strict";

const users = [...document.querySelectorAll(".block-user:not(:disabled)")];
const blockAll = byId("block-all");
const inviteCode = byId("invite-code");

function updateAll() {
    const blocked = users.filter((box) => box.checked).length;
    blockAll.checked = Boolean(blocked) && blocked === users.length;
    blockAll.indeterminate = blocked > 0 && blocked < users.length;
    blockAll.disabled = !users.length;
}

async function updateUser(box, checked) {
    const previous = box.checked;
    box.checked = checked;
    box.disabled = true;
    try {
        await requestJSON("/api/update-user-access/", {
            method: "POST", body: {user_id: Number(box.value), is_blocked: checked},
        });
        return true;
    } catch (error) {
        box.checked = previous;
        feedback("accounts-feedback", error.message, true);
        return false;
    } finally {
        box.disabled = false;
    }
}

for (const box of users) {
    box.addEventListener("change", async () => {
        const desired = box.checked;
        box.checked = !desired;
        if (await updateUser(box, desired)) feedback("accounts-feedback", "访问权限已更新。");
        updateAll();
    });
}
blockAll.addEventListener("change", async () => {
    const desired = blockAll.checked;
    blockAll.disabled = true;
    const results = await Promise.all(users.filter((box) => box.checked !== desired).map((box) => updateUser(box, desired)));
    if (results.every(Boolean)) feedback("accounts-feedback", "访问权限已更新。");
    updateAll();
});
byId("generate-code").addEventListener("click", async () => {
    try {
        const data = await requestJSON("/api/generate-invite-code/", {method: "POST"});
        inviteCode.value = data.code;
        byId("copy-code").disabled = false;
        feedback("invite-feedback", "邀请码已生成。");
    } catch (error) {
        feedback("invite-feedback", error.message, true);
    }
});
byId("copy-code").addEventListener("click", async () => {
    try {
        await navigator.clipboard.writeText(inviteCode.value);
        feedback("invite-feedback", "已复制邀请码。");
    } catch {
        inviteCode.select();
        feedback("invite-feedback", "邀请码已选中，请使用系统复制快捷键。");
    }
});
updateAll();

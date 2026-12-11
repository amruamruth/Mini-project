// ==========================================
// PARENT DASHBOARD
// ==========================================

let parentChildrenCache = [];
let parentHistoryCache = [];

async function loadParentPortal() {
    if (!document.getElementById("childName")) return;

    await Promise.all([loadParentChildren(), loadParentNotifications()]);
}

async function loadParentChildren() {
    try {
        const res = await apiFetch("/api/parent/children");
        parentChildrenCache = res.children || [];

        const selectorCard = document.getElementById("childSelectorCard");
        const selectEl = document.getElementById("childSelect");

        if (parentChildrenCache.length === 0) {
            document.getElementById("childName").textContent = "No linked student found";
            document.getElementById("parentHistoryBody").innerHTML =
                '<tr><td colspan="2" class="empty-state">No child is currently linked to your account. Please contact the Principal.</td></tr>';
            return;
        }

        if (parentChildrenCache.length > 1) {
            selectorCard.style.display = "block";
        } else {
            selectorCard.style.display = "none";
        }

        const prevSelected = selectEl.value;
        selectEl.innerHTML = "";
        parentChildrenCache.forEach(c => {
            const opt = document.createElement("option");
            opt.value = c.student_id;
            opt.textContent = `${c.student_name} (${c.roll_number}) — ${c.class_name} ${c.section}`;
            selectEl.appendChild(opt);
        });

        if (prevSelected && parentChildrenCache.some(c => String(c.student_id) === String(prevSelected))) {
            selectEl.value = prevSelected;
        } else {
            selectEl.value = parentChildrenCache[0].student_id;
        }

        await onChildChange();
    } catch (err) {
        console.error("Load parent children error:", err);
    }
}

async function onChildChange() {
    const studentId = document.getElementById("childSelect")?.value;
    if (!studentId) return;

    try {
        const res = await apiFetch(`/api/parent/children/${studentId}/attendance`);
        const st = res.student;
        parentHistoryCache = res.history || [];

        document.getElementById("childName").textContent = st.student_name;
        document.getElementById("childRoll").textContent = st.roll_number;
        document.getElementById("childClass").textContent = `${st.class_name} - Section ${st.section}`;
        document.getElementById("childClassBadge").textContent = `${st.class_name} ${st.section}`;

        document.getElementById("pStatTotal").textContent = st.total_days;
        document.getElementById("pStatPresent").textContent = st.present_days;
        document.getElementById("pStatAbsent").textContent = st.absent_days;
        document.getElementById("pStatLate").textContent = st.late_days;
        document.getElementById("pStatPct").textContent = formatPct(
            st.attendance_percentage,
            st.has_attendance
        );

        const pctCard = document.getElementById("pStatPctCard");
        const standingBadge = document.getElementById("childStandingBadge");
        const alertBanner = document.getElementById("lowAttendanceAlertBanner");

        if (!st.has_attendance) {
            pctCard.className = "stat-card";
            standingBadge.innerHTML = '<span class="badge badge-info">No Attendance Recorded</span>';
            alertBanner.style.display = "none";
        } else if (st.is_below_75) {
            pctCard.className = "stat-card stat-danger";
            standingBadge.innerHTML = '<span class="badge badge-danger">Below 75% (Irregular)</span>';
            alertBanner.style.display = "flex";
            document.getElementById("lowAttendanceAlertText").textContent =
                st.low_attendance_warning ||
                "Warning: Your child's attendance has fallen below 75%. Please contact the school.";
        } else {
            pctCard.className = "stat-card stat-success";
            standingBadge.innerHTML = '<span class="badge badge-success">Good Standing (&ge; 75%)</span>';
            alertBanner.style.display = "none";
        }

        renderParentHistoryTable();
    } catch (err) {
        console.error("Load child attendance error:", err);
    }
}

function renderParentHistoryTable() {
    const tbody = document.getElementById("parentHistoryBody");
    if (!tbody) return;
    const statusFilter = document.getElementById("parentHistoryStatusFilter")?.value || "";
    const filtered = parentHistoryCache.filter(h => !statusFilter || h.status === statusFilter);

    if (filtered.length === 0) {
        tbody.innerHTML = '<tr><td colspan="2" class="empty-state">No attendance records found.</td></tr>';
        return;
    }

    tbody.innerHTML = filtered.map(h => `
        <tr>
            <td>${escapeHtml(h.attendance_date)}</td>
            <td><span class="badge badge-${h.status.toLowerCase()}">${escapeHtml(h.status)}</span></td>
        </tr>
    `).join("");
}

async function loadParentNotifications() {
    const fullList = document.getElementById("parentNotificationsList");
    const ovList = document.getElementById("parentOverviewNotifs");
    const badge = document.getElementById("parentNotifBadge");

    try {
        const res = await apiFetch("/api/parent/notifications");
        const notifs = res.notifications || [];
        const unreadCount = notifs.filter(n => !n.is_read).length;

        if (badge) {
            if (unreadCount > 0) {
                badge.textContent = unreadCount;
                badge.style.display = "inline-block";
            } else {
                badge.style.display = "none";
            }
        }

        const renderList = (items, allowMark) => {
            if (items.length === 0) {
                return '<div class="empty-state">No notifications or alerts.</div>';
            }
            return items.map(n => `
                <div class="notif-item ${n.is_read ? "" : "unread"}">
                    <div>
                        <div>${escapeHtml(n.message)}</div>
                        <div class="notif-meta">
                            ${escapeHtml(n.student_name)} (${escapeHtml(n.roll_number)}) &bull;
                            ${n.created_at ? escapeHtml(n.created_at.replace("T", " ").slice(0, 16)) : ""}
                        </div>
                    </div>
                    ${allowMark && !n.is_read
                        ? `<button type="button" class="btn btn-secondary btn-sm" onclick="markParentNotificationRead(${n.notification_id})">Mark Read</button>`
                        : ""}
                </div>
            `).join("");
        };

        if (ovList) ovList.innerHTML = renderList(notifs.slice(0, 4), false);
        if (fullList) fullList.innerHTML = renderList(notifs, true);
    } catch (err) {
        console.error("Load parent notifications error:", err);
    }
}

async function markParentNotificationRead(notifId) {
    try {
        await apiFetch(`/api/parent/notifications/${notifId}/read`, { method: "PATCH" });
        await loadParentNotifications();
    } catch (err) {
        alert(err.message);
    }
}

async function markAllParentNotificationsRead() {
    try {
        await apiFetch("/api/parent/notifications/read-all", { method: "PATCH" });
        await loadParentNotifications();
    } catch (err) {
        alert(err.message);
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", loadParentPortal);
} else {
    loadParentPortal();
}

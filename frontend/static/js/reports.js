// ==========================================
// REPORTS & CSV EXPORT
// ==========================================

let reportStudentsAll = [];

async function initReportsPage() {
    if (!document.getElementById("repStudentBody")) return;

    try {
        const res = await apiFetch("/api/reports/filters");
        const role = res.role;

        const roleLabel = document.getElementById("sidebarRoleLabel");
        const backLink = document.getElementById("backDashboardLink");
        if (roleLabel) roleLabel.textContent = `${role} Reports`;
        if (backLink) {
            backLink.href = role === "Principal" ? "/principal-dashboard" : "/teacher-dashboard";
            backLink.textContent = role === "Principal" ? "Principal Dashboard" : "Teacher Dashboard";
        }

        const classSel = document.getElementById("repClassFilter");
        classSel.innerHTML = '<option value="">All Accessible Classes</option>';
        (res.classes || []).forEach(c => {
            const opt = document.createElement("option");
            opt.value = c.class_id;
            opt.textContent = `${c.class_name} - Section ${c.section}`;
            classSel.appendChild(opt);
        });

        reportStudentsAll = res.students || [];
        populateReportStudentDropdown("");

        await loadReports();
    } catch (err) {
        setStatusMsg("reportMessage", err.message, false);
    }
}

function populateReportStudentDropdown(classId) {
    const stuSel = document.getElementById("repStudentFilter");
    if (!stuSel) return;
    stuSel.innerHTML = '<option value="">All Students</option>';
    const filtered = classId
        ? reportStudentsAll.filter(s => String(s.class_id) === String(classId))
        : reportStudentsAll;
    filtered.forEach(s => {
        const opt = document.createElement("option");
        opt.value = s.student_id;
        opt.textContent = `${s.student_name} (${s.roll_number})`;
        stuSel.appendChild(opt);
    });
}

function onReportClassFilterChange() {
    const classId = document.getElementById("repClassFilter")?.value || "";
    populateReportStudentDropdown(classId);
}

function onDailyDateChange() {
    if (document.getElementById("repDateFilter").value) {
        document.getElementById("repMonthFilter").value = "";
    }
}

function onMonthChange() {
    if (document.getElementById("repMonthFilter").value) {
        document.getElementById("repDateFilter").value = "";
    }
}

function buildReportQueryParams() {
    const params = new URLSearchParams();
    const classId = document.getElementById("repClassFilter")?.value;
    const studentId = document.getElementById("repStudentFilter")?.value;
    const dateVal = document.getElementById("repDateFilter")?.value;
    const monthVal = document.getElementById("repMonthFilter")?.value;
    const below75 = document.getElementById("repBelow75Only")?.value;

    if (classId) params.set("class_id", classId);
    if (studentId) params.set("student_id", studentId);
    if (dateVal) params.set("date", dateVal);
    else if (monthVal) params.set("month", monthVal);
    if (below75 === "true") params.set("below_75", "true");
    return params;
}

async function loadReports() {
    setStatusMsg("reportMessage", "", true);
    const params = buildReportQueryParams();
    try {
        const res = await apiFetch("/api/reports/summary?" + params.toString());

        const totals = res.totals || {};
        document.getElementById("rStatPresent").textContent = totals.present_days || 0;
        document.getElementById("rStatAbsent").textContent = totals.absent_days || 0;
        document.getElementById("rStatLate").textContent = totals.late_days || 0;
        document.getElementById("rStatPct").textContent = formatPct(
            totals.attendance_percentage || 0,
            totals.has_attendance
        );
        document.getElementById("rStatBelow75").textContent = (res.below_75_students || []).length;

        renderStudentWiseReport(res.student_wise || []);
        renderClassWiseReport(res.class_wise || []);
        renderDailyReport(res.daily_records || []);
        renderBelow75Report(res.below_75_students || []);
    } catch (err) {
        setStatusMsg("reportMessage", err.message, false);
    }
}

function renderStudentWiseReport(rows) {
    const tbody = document.getElementById("repStudentBody");
    if (rows.length === 0) {
        tbody.innerHTML = '<tr><td colspan="9" class="empty-state">No matching student records.</td></tr>';
        return;
    }
    tbody.innerHTML = rows.map(r => {
        const pctStr = formatPct(r.attendance_percentage, r.has_attendance);
        let standing = '<span class="badge badge-info">No Records</span>';
        if (r.has_attendance) {
            standing = r.is_below_75
                ? '<span class="badge badge-danger">Below 75%</span>'
                : '<span class="badge badge-success">Regular (&ge;75%)</span>';
        }
        return `
            <tr>
                <td>${escapeHtml(r.roll_number)}</td>
                <td><strong>${escapeHtml(r.student_name)}</strong></td>
                <td>${escapeHtml(r.class_name)} - ${escapeHtml(r.section)}</td>
                <td>${r.present_days}</td>
                <td>${r.absent_days}</td>
                <td>${r.late_days}</td>
                <td>${r.total_days}</td>
                <td><strong>${pctStr}</strong></td>
                <td>${standing}</td>
            </tr>
        `;
    }).join("");
}

function renderClassWiseReport(rows) {
    const tbody = document.getElementById("repClassBody");
    if (rows.length === 0) {
        tbody.innerHTML = '<tr><td colspan="8" class="empty-state">No matching class records.</td></tr>';
        return;
    }
    tbody.innerHTML = rows.map(r => `
        <tr>
            <td><strong>${escapeHtml(r.class_name)}</strong></td>
            <td>${escapeHtml(r.section)}</td>
            <td>${r.total_students}</td>
            <td>${r.present_days}</td>
            <td>${r.absent_days}</td>
            <td>${r.late_days}</td>
            <td>${r.total_records}</td>
            <td><strong>${formatPct(r.attendance_percentage, r.has_attendance)}</strong></td>
        </tr>
    `).join("");
}

function renderDailyReport(rows) {
    const tbody = document.getElementById("repDailyBody");
    if (rows.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No daily attendance records found.</td></tr>';
        return;
    }
    tbody.innerHTML = rows.map(r => `
        <tr>
            <td>${escapeHtml(r.attendance_date)}</td>
            <td>${escapeHtml(r.roll_number)}</td>
            <td>${escapeHtml(r.student_name)}</td>
            <td>${escapeHtml(r.class_name)} - ${escapeHtml(r.section)}</td>
            <td><span class="badge badge-${r.status.toLowerCase()}">${escapeHtml(r.status)}</span></td>
            <td>${escapeHtml(r.teacher_name)}</td>
        </tr>
    `).join("");
}

function renderBelow75Report(rows) {
    const tbody = document.getElementById("repBelow75Body");
    if (rows.length === 0) {
        tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No students below 75% attendance.</td></tr>';
        return;
    }
    tbody.innerHTML = rows.map(r => `
        <tr>
            <td>${escapeHtml(r.roll_number)}</td>
            <td><strong>${escapeHtml(r.student_name)}</strong></td>
            <td>${escapeHtml(r.class_name)} - ${escapeHtml(r.section)}</td>
            <td>${r.present_days}P / ${r.absent_days}A / ${r.late_days}L</td>
            <td>${r.total_days}</td>
            <td><span class="badge badge-danger">${r.attendance_percentage}%</span></td>
        </tr>
    `).join("");
}

function switchReportTab(tabId, btnEl) {
    document.querySelectorAll(".tab-content").forEach(el => el.classList.remove("active"));
    document.querySelectorAll(".tab-btn").forEach(el => el.classList.remove("active"));
    document.getElementById(tabId)?.classList.add("active");
    if (btnEl) btnEl.classList.add("active");
}

function exportReportCsv(reportType) {
    const params = buildReportQueryParams();
    params.set("report_type", reportType);
    window.location.href = "/api/reports/export-csv?" + params.toString();
}

function resetReportFilters() {
    document.getElementById("repClassFilter").value = "";
    populateReportStudentDropdown("");
    document.getElementById("repStudentFilter").value = "";
    document.getElementById("repDateFilter").value = "";
    document.getElementById("repMonthFilter").value = "";
    document.getElementById("repBelow75Only").value = "false";
    loadReports();
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initReportsPage);
} else {
    initReportsPage();
}

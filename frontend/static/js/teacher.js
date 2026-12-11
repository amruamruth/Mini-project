// ==========================================
// TEACHER DASHBOARD & ATTENDANCE WORKSPACE
// ==========================================

let teacherAssignedClasses = [];
let loadedAttendanceStudents = [];
let loadedAttendanceIsEdit = false;

async function initTeacherOrAttendancePage() {
    const isTeacherDash = Boolean(document.getElementById("teacherClassesBody"));
    const isStandaloneAttendance = Boolean(document.getElementById("teacherAttendanceView"));

    if (!isTeacherDash && !isStandaloneAttendance) return;

    const attDateInput = document.getElementById("attDateInput");
    if (attDateInput && !attDateInput.value) {
        attDateInput.value = new Date().toISOString().slice(0, 10);
    }

    if (isStandaloneAttendance) {
        const me = await loadCurrentUserInfo();
        if (!me) return;
        const roleLabel = document.getElementById("sidebarRoleLabel");
        const nav = document.getElementById("dynamicSidebarNav");

        if (me.role === "Principal") {
            if (roleLabel) roleLabel.textContent = "Principal Viewer";
            if (nav) {
                nav.innerHTML = `
                    <a class="nav-item" href="/principal-dashboard">Principal Dashboard</a>
                    <a class="nav-item active" href="/attendance">Attendance Viewer</a>
                    <a class="nav-item" href="/reports">Attendance Reports</a>
                `;
            }
            document.getElementById("principalAttendanceView").style.display = "block";
            await loadClassesForPrincipalAttendanceStandalone();
            await loadPrincipalAttendanceStandalone();
            return;
        }

        if (roleLabel) roleLabel.textContent = "Teacher Workspace";
        if (nav) {
            nav.innerHTML = `
                <a class="nav-item" href="/teacher-dashboard">Teacher Dashboard</a>
                <a class="nav-item active" href="/attendance">Attendance Workspace</a>
                <a class="nav-item" href="/reports">Class Reports</a>
            `;
        }
        document.getElementById("teacherAttendanceView").style.display = "block";
        await loadTeacherClasses();
        return;
    }

    // Teacher Dashboard
    await loadTeacherClasses();
    await loadTeacherHistory();
    await loadTeacherIrregular();
}

async function loadClassesForPrincipalAttendanceStandalone() {
    try {
        const res = await apiFetch("/api/principal/classes");
        const sel = document.getElementById("attFilterClass");
        if (!sel) return;
        sel.innerHTML = '<option value="">All Classes</option>';
        (res.classes || []).forEach(c => {
            const opt = document.createElement("option");
            opt.value = c.class_id;
            opt.textContent = `${c.class_name} - Section ${c.section}`;
            sel.appendChild(opt);
        });
    } catch (err) {
        console.error(err);
    }
}

async function loadPrincipalAttendanceStandalone() {
    const tbody = document.getElementById("principalAttendanceStandaloneBody");
    if (!tbody) return;
    const params = new URLSearchParams();
    const cid = document.getElementById("attFilterClass")?.value;
    const d = document.getElementById("attFilterDate")?.value;
    const st = document.getElementById("attFilterStatus")?.value;
    if (cid) params.set("class_id", cid);
    if (d) params.set("date", d);
    if (st) params.set("status", st);

    try {
        const res = await apiFetch("/api/principal/attendance?" + params.toString());
        const rows = res.records || [];
        if (rows.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No attendance records found.</td></tr>';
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
    } catch (err) {
        console.error(err);
    }
}

async function loadTeacherClasses() {
    try {
        const res = await apiFetch("/api/teacher/classes");
        teacherAssignedClasses = res.classes || [];

        const statClasses = document.getElementById("tStatClasses");
        const statStudents = document.getElementById("tStatStudents");
        if (statClasses) statClasses.textContent = teacherAssignedClasses.length;
        if (statStudents) {
            statStudents.textContent = teacherAssignedClasses.reduce((sum, c) => sum + c.student_count, 0);
        }

        // Populate dropdowns
        ["rosterClassSelect", "attClassSelect", "historyClassSelect"].forEach(id => {
            const sel = document.getElementById(id);
            if (!sel) return;
            const prev = sel.value;
            sel.innerHTML = id === "historyClassSelect"
                ? '<option value="">All Assigned Classes</option>'
                : '<option value="">Select Assigned Class</option>';
            teacherAssignedClasses.forEach(c => {
                const opt = document.createElement("option");
                opt.value = c.class_id;
                opt.textContent = `${c.class_name} - Section ${c.section} (${c.student_count} students)`;
                sel.appendChild(opt);
            });
            if (prev) sel.value = prev;
            else if (id !== "historyClassSelect" && teacherAssignedClasses.length > 0) {
                sel.value = teacherAssignedClasses[0].class_id;
            }
        });

        const tbody = document.getElementById("teacherClassesBody");
        if (tbody) {
            if (teacherAssignedClasses.length === 0) {
                tbody.innerHTML = '<tr><td colspan="4" class="empty-state">No classes assigned to your account yet. Contact the Principal.</td></tr>';
            } else {
                tbody.innerHTML = teacherAssignedClasses.map(c => `
                    <tr>
                        <td><strong>${escapeHtml(c.class_name)}</strong></td>
                        <td>${escapeHtml(c.section)}</td>
                        <td>${c.student_count}</td>
                        <td>
                            <div class="action-group">
                                <button type="button" class="btn btn-secondary btn-sm" onclick="selectRosterClass(${c.class_id})">View Students</button>
                                <button type="button" class="btn btn-primary btn-sm" onclick="jumpToMarkAttendance(${c.class_id})">Mark Attendance</button>
                            </div>
                        </td>
                    </tr>
                `).join("");
            }
        }

        if (document.getElementById("rosterClassSelect")?.value) {
            await loadClassRoster();
        }
    } catch (err) {
        console.error("Load teacher classes error:", err);
    }
}

function selectRosterClass(classId) {
    const sel = document.getElementById("rosterClassSelect");
    if (sel) {
        sel.value = classId;
        loadClassRoster();
    }
}

function jumpToMarkAttendance(classId) {
    const sel = document.getElementById("attClassSelect");
    if (sel) sel.value = classId;
    switchSection("markAttendanceSection");
    loadAttendanceSheet();
}

async function loadClassRoster() {
    const tbody = document.getElementById("rosterTableBody");
    const classId = document.getElementById("rosterClassSelect")?.value;
    if (!tbody) return;
    if (!classId) {
        tbody.innerHTML = '<tr><td colspan="8" class="empty-state">Select an assigned class to view students.</td></tr>';
        return;
    }

    try {
        const res = await apiFetch(`/api/teacher/classes/${classId}/students`);
        const students = res.students || [];
        if (students.length === 0) {
            tbody.innerHTML = '<tr><td colspan="8" class="empty-state">No students enrolled in this class.</td></tr>';
            return;
        }
        tbody.innerHTML = students.map(s => {
            const pctStr = formatPct(s.attendance_percentage, s.has_attendance);
            const pctBadge = s.is_below_75
                ? `<span class="badge badge-danger">${pctStr}</span>`
                : `<span class="badge badge-success">${pctStr}</span>`;
            return `
                <tr>
                    <td>${escapeHtml(s.roll_number)}</td>
                    <td><strong>${escapeHtml(s.student_name)}</strong></td>
                    <td>${s.present_days}</td>
                    <td>${s.absent_days}</td>
                    <td>${s.late_days}</td>
                    <td>${s.total_days}</td>
                    <td>${pctBadge}</td>
                    <td>
                        <button type="button" class="btn btn-outline-danger btn-sm"
                            onclick="openReportModal(${s.student_id}, '${escapeHtml(s.student_name)}', '${escapeHtml(s.roll_number)}')">
                            Report Irregular
                        </button>
                    </td>
                </tr>
            `;
        }).join("");
    } catch (err) {
        tbody.innerHTML = `<tr><td colspan="8" class="empty-state">${escapeHtml(err.message)}</td></tr>`;
    }
}

async function loadAttendanceSheet() {
    const classId = document.getElementById("attClassSelect")?.value;
    const dateVal = document.getElementById("attDateInput")?.value;
    const tbody = document.getElementById("attendanceSheetBody");
    const banner = document.getElementById("attendanceModeBanner");
    const modeText = document.getElementById("attendanceModeText");
    const saveBtn = document.getElementById("saveAttendanceBtn");
    const updateBtn = document.getElementById("updateAttendanceBtn");

    setStatusMsg("attendanceSaveMsg", "", true);

    if (!classId || !dateVal) {
        setStatusMsg("attendanceSaveMsg", "Please select both a class and an attendance date.", false);
        return;
    }

    try {
        const res = await apiFetch(
            `/api/teacher/attendance?class_id=${encodeURIComponent(classId)}&date=${encodeURIComponent(dateVal)}`
        );
        loadedAttendanceStudents = res.students || [];
        loadedAttendanceIsEdit = Boolean(res.already_marked);

        if (loadedAttendanceStudents.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" class="empty-state">No students in this class.</td></tr>';
            banner.style.display = "none";
            saveBtn.style.display = "none";
            updateBtn.style.display = "none";
            return;
        }

        banner.style.display = "flex";
        if (loadedAttendanceIsEdit) {
            banner.className = "alert-banner alert-info";
            modeText.textContent = `Attendance already recorded for ${res.attendance_date}. You are in Edit Mode.`;
            saveBtn.style.display = "none";
            updateBtn.style.display = "inline-flex";
        } else {
            banner.className = "alert-banner alert-success";
            modeText.textContent = `New Attendance Sheet for ${res.attendance_date}. Mark each student below.`;
            saveBtn.style.display = "inline-flex";
            updateBtn.style.display = "none";
        }

        tbody.innerHTML = loadedAttendanceStudents.map(s => {
            const current = s.status || "Present";
            const pct = formatPct(s.attendance_percentage, s.has_attendance);
            const pctBadge = s.is_below_75
                ? `<span class="badge badge-danger">${pct}</span>`
                : `<span class="badge badge-info">${pct}</span>`;

            return `
                <tr>
                    <td>${escapeHtml(s.roll_number)}</td>
                    <td><strong>${escapeHtml(s.student_name)}</strong></td>
                    <td>${pctBadge}</td>
                    <td>
                        <div class="att-status-group">
                            <label class="att-pill">
                                <input type="radio" name="att_${s.student_id}" value="Present" ${current === "Present" ? "checked" : ""}>
                                <span>Present</span>
                            </label>
                            <label class="att-pill">
                                <input type="radio" name="att_${s.student_id}" value="Absent" ${current === "Absent" ? "checked" : ""}>
                                <span>Absent</span>
                            </label>
                            <label class="att-pill">
                                <input type="radio" name="att_${s.student_id}" value="Late" ${current === "Late" ? "checked" : ""}>
                                <span>Late</span>
                            </label>
                        </div>
                    </td>
                </tr>
            `;
        }).join("");
    } catch (err) {
        setStatusMsg("attendanceSaveMsg", err.message, false);
    }
}

function markAllPresent() {
    loadedAttendanceStudents.forEach(s => {
        const radio = document.querySelector(`input[name="att_${s.student_id}"][value="Present"]`);
        if (radio) radio.checked = true;
    });
}

async function submitAttendance(isEdit) {
    const classId = document.getElementById("attClassSelect")?.value;
    const dateVal = document.getElementById("attDateInput")?.value;

    const records = loadedAttendanceStudents.map(s => {
        const checked = document.querySelector(`input[name="att_${s.student_id}"]:checked`);
        return {
            student_id: s.student_id,
            status: checked ? checked.value : "Present",
        };
    });

    try {
        const res = await apiFetch("/api/teacher/attendance", {
            method: isEdit ? "PUT" : "POST",
            body: JSON.stringify({
                class_id: classId,
                attendance_date: dateVal,
                records,
            }),
        });
        let msg = res.message;
        if (res.alerts_created > 0) {
            msg += ` (${res.alerts_created} low-attendance parent alert(s) triggered!)`;
        }
        setStatusMsg("attendanceSaveMsg", msg, true);
        await loadAttendanceSheet();
        await loadClassRoster();
        await loadTeacherHistory();
        await loadTeacherIrregular();
    } catch (err) {
        setStatusMsg("attendanceSaveMsg", err.message, false);
    }
}

async function loadTeacherHistory() {
    const tbody = document.getElementById("teacherHistoryBody");
    if (!tbody) return;

    const params = new URLSearchParams();
    const cid = document.getElementById("historyClassSelect")?.value;
    const sd = document.getElementById("historyStartDate")?.value;
    const ed = document.getElementById("historyEndDate")?.value;
    if (cid) params.set("class_id", cid);
    if (sd) params.set("start_date", sd);
    if (ed) params.set("end_date", ed);

    try {
        const res = await apiFetch("/api/teacher/attendance/history?" + params.toString());
        const records = res.records || [];
        if (records.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No attendance history found.</td></tr>';
            return;
        }
        tbody.innerHTML = records.map(r => `
            <tr>
                <td>${escapeHtml(r.attendance_date)}</td>
                <td>${escapeHtml(r.roll_number)}</td>
                <td>${escapeHtml(r.student_name)}</td>
                <td>${escapeHtml(r.class_name)} - ${escapeHtml(r.section)}</td>
                <td><span class="badge badge-${r.status.toLowerCase()}">${escapeHtml(r.status)}</span></td>
                <td>
                    <select onchange="quickEditAttendance(${r.attendance_id}, this.value)" style="padding:4px 8px; border-radius:6px; border:1px solid #cbd5e1;">
                        <option value="Present" ${r.status === "Present" ? "selected" : ""}>Present</option>
                        <option value="Absent" ${r.status === "Absent" ? "selected" : ""}>Absent</option>
                        <option value="Late" ${r.status === "Late" ? "selected" : ""}>Late</option>
                    </select>
                </td>
            </tr>
        `).join("");
    } catch (err) {
        console.error("Load history error:", err);
    }
}

async function quickEditAttendance(attendanceId, newStatus) {
    try {
        await apiFetch(`/api/teacher/attendance/${attendanceId}`, {
            method: "PUT",
            body: JSON.stringify({ status: newStatus }),
        });
        await loadTeacherHistory();
        await loadClassRoster();
        await loadTeacherIrregular();
    } catch (err) {
        alert(err.message);
        await loadTeacherHistory();
    }
}

async function loadTeacherIrregular() {
    const tbody = document.getElementById("teacherIrregularBody");
    const statIrregular = document.getElementById("tStatIrregular");
    if (!tbody && !statIrregular) return;

    try {
        const res = await apiFetch("/api/teacher/irregular-students");
        const list = res.irregular_students || [];
        if (statIrregular) statIrregular.textContent = list.length;

        if (!tbody) return;
        if (list.length === 0) {
            tbody.innerHTML = '<tr><td colspan="7" class="empty-state">No students below 75% in your assigned classes.</td></tr>';
            return;
        }
        tbody.innerHTML = list.map(s => `
            <tr>
                <td>${escapeHtml(s.roll_number)}</td>
                <td><strong>${escapeHtml(s.student_name)}</strong></td>
                <td>${escapeHtml(s.class_name)} - ${escapeHtml(s.section)}</td>
                <td>${s.present_days}P / ${s.absent_days}A / ${s.late_days}L</td>
                <td>${s.total_days}</td>
                <td><span class="badge badge-danger">${s.attendance_percentage}%</span></td>
                <td>
                    <button type="button" class="btn btn-danger btn-sm"
                        onclick="openReportModal(${s.student_id}, '${escapeHtml(s.student_name)}', '${escapeHtml(s.roll_number)}')">
                        Report to Principal &amp; Parent
                    </button>
                </td>
            </tr>
        `).join("");
    } catch (err) {
        console.error("Load teacher irregular error:", err);
    }
}

function openReportModal(studentId, studentName, rollNumber) {
    document.getElementById("report_student_id").value = studentId;
    document.getElementById("reportStudentLabel").textContent = `Student: ${studentName} (Roll: ${rollNumber})`;
    document.getElementById("report_reason").value = "";
    setStatusMsg("reportIrregularMsg", "", true);
    openModal("reportIrregularModal");
}

function closeReportModal() {
    closeModal("reportIrregularModal");
}

const reportIrregularForm = document.getElementById("reportIrregularForm");
if (reportIrregularForm) {
    reportIrregularForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const student_id = document.getElementById("report_student_id").value;
        const reason = document.getElementById("report_reason").value.trim();
        try {
            const res = await apiFetch("/api/teacher/report-irregular", {
                method: "POST",
                body: JSON.stringify({ student_id, reason }),
            });
            setStatusMsg("reportIrregularMsg", res.message, true);
            setTimeout(() => closeReportModal(), 1200);
        } catch (err) {
            setStatusMsg("reportIrregularMsg", err.message, false);
        }
    });
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initTeacherOrAttendancePage);
} else {
    initTeacherOrAttendancePage();
}

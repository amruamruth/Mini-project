// ==========================================
// SHARED UTILITIES & AUTHENTICATION
// ==========================================

function escapeHtml(value) {
    if (value === null || value === undefined) return "";
    return String(value)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function formatPct(pct, hasAttendance) {
    if (!hasAttendance) return "0% (Not Available)";
    return `${Number(pct).toFixed(2).replace(/\.00$/, "")}%`;
}

function setStatusMsg(elementId, message, isSuccess) {
    const el = document.getElementById(elementId);
    if (!el) return;
    el.textContent = message || "";
    el.className = "status-msg " + (isSuccess ? "success" : "error");
}

function toggleSidebar() {
    const sidebar = document.getElementById("sidebar");
    if (sidebar) {
        sidebar.classList.toggle("open");
    }
}

function switchSection(sectionId) {
    const panels = document.querySelectorAll(".section-panel");
    panels.forEach(p => p.classList.remove("active"));

    const target = document.getElementById(sectionId);
    if (target) target.classList.add("active");

    const navBtns = document.querySelectorAll(".sidebar-nav button.nav-item");
    navBtns.forEach(btn => {
        btn.classList.toggle("active", btn.dataset.section === sectionId);
    });

    const titleEl = document.getElementById("pageTitle");
    const activeBtn = document.querySelector(`.sidebar-nav button[data-section="${sectionId}"]`);
    if (titleEl && activeBtn) {
        const label = activeBtn.querySelector("span")
            ? activeBtn.querySelector("span").textContent
            : activeBtn.textContent;
        titleEl.textContent = label.trim();
    }

    const sidebar = document.getElementById("sidebar");
    if (sidebar && window.innerWidth <= 900) {
        sidebar.classList.remove("open");
    }
}

function openModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.add("open");
}

function closeModal(modalId) {
    const modal = document.getElementById(modalId);
    if (modal) modal.classList.remove("open");
}

async function apiFetch(url, options = {}) {
    const config = {
        credentials: "same-origin",
        ...options,
        headers: {
            ...(options.body ? { "Content-Type": "application/json" } : {}),
            ...(options.headers || {}),
        },
    };
    const response = await fetch(url, config);
    const result = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(result.message || `Request failed (${response.status})`);
    }
    return result;
}

async function loadCurrentUserInfo() {
    const chip = document.getElementById("currentUserChip");
    if (!chip) return null;
    try {
        const me = await apiFetch("/api/auth/me");
        chip.textContent = `${me.display_name || me.username} (${me.role})`;
        return me;
    } catch (err) {
        console.error("Failed to fetch current user:", err);
        return null;
    }
}

// ==========================================
// 1. LOGIN FUNCTIONALITY
// ==========================================

const loginForm = document.getElementById("loginForm");

if (loginForm) {
    loginForm.addEventListener("submit", async function (event) {
        event.preventDefault();

        const username = document.getElementById("username").value.trim();
        const password = document.getElementById("password").value;
        const message = document.getElementById("message");
        const loginButton = document.getElementById("loginButton");

        message.style.color = "#dc2626";
        message.textContent = "";

        loginButton.disabled = true;
        loginButton.textContent = "Logging in...";

        try {
            const response = await fetch("/api/auth/login", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({ username, password }),
            });

            const result = await response.json();

            if (!response.ok) {
                throw new Error(result.message || "Login failed");
            }

            message.style.color = "#16a34a";
            message.textContent = "Login successful! Redirecting...";

            if (result.role === "Principal") {
                window.location.href = "/principal-dashboard";
            } else if (result.role === "Teacher") {
                window.location.href = "/teacher-dashboard";
            } else if (result.role === "Parent") {
                window.location.href = "/parent-dashboard";
            } else {
                message.style.color = "#dc2626";
                message.textContent = "Unknown user role.";
            }
        } catch (error) {
            message.style.color = "#dc2626";
            message.textContent = error.message;
        } finally {
            loginButton.disabled = false;
            loginButton.textContent = "Login";
        }
    });
}

// ==========================================
// 2. LOGOUT FUNCTIONALITY
// ==========================================

async function logout() {
    try {
        const response = await fetch("/api/auth/logout", {
            method: "POST",
            credentials: "same-origin",
        });
        const result = await response.json().catch(() => ({}));
        if (response.ok) {
            window.location.replace("/");
        } else {
            alert(result.message || "Logout failed.");
        }
    } catch (error) {
        console.error("Logout error:", error);
        alert("Unable to logout. Please try again.");
    }
}

// ==========================================
// 3. PRINCIPAL DASHBOARD STATE & DATA
// ==========================================

let principalClassesCache = [];
let principalStudentsCache = [];
let principalTeachersCache = [];
let principalParentsCache = [];

async function loadPrincipalOverview() {
    if (!document.getElementById("statStudents")) return;
    try {
        const res = await apiFetch("/api/principal/overview");
        const ov = res.overview;

        document.getElementById("statStudents").textContent = ov.total_students;
        document.getElementById("statTeachers").textContent = ov.total_teachers;
        document.getElementById("statTeachersSub").textContent = `${ov.active_teachers} active`;
        document.getElementById("statClasses").textContent = ov.total_classes;
        document.getElementById("statParentsSub").textContent = `${ov.total_parents} registered parents`;
        document.getElementById("statOverallPct").textContent = formatPct(
            ov.overall_attendance_percentage,
            ov.overall_has_attendance
        );
        document.getElementById("statOverallRecords").textContent = `${ov.overall_records} attendance records`;
        document.getElementById("statTodayTotal").textContent = ov.today_total;
        document.getElementById("statTodayBreakdown").textContent =
            `${ov.today_present}P / ${ov.today_absent}A / ${ov.today_late}L (${ov.today_date})`;
        document.getElementById("statIrregular").textContent = ov.irregular_students_count;

        const badge = document.getElementById("notifBadge");
        if (badge) {
            if (ov.unread_notifications_count > 0) {
                badge.textContent = ov.unread_notifications_count;
                badge.style.display = "inline-block";
            } else {
                badge.style.display = "none";
            }
        }
    } catch (error) {
        console.error("Overview error:", error);
    }
}

// ==========================================
// 4. CLASSES MANAGEMENT
// ==========================================

async function loadClasses() {
    try {
        const result = await apiFetch("/api/principal/classes");
        principalClassesCache = result.classes || [];

        const selectIds = ["class_id", "edit_student_class_id", "assign_class_id", "studentClassFilter", "attFilterClass"];
        selectIds.forEach(id => {
            const el = document.getElementById(id);
            if (!el) return;
            const prevVal = el.value;
            const placeholder = (id === "studentClassFilter" || id === "attFilterClass")
                ? "All Classes"
                : "Select Class";
            el.innerHTML = `<option value="">${placeholder}</option>`;
            principalClassesCache.forEach(item => {
                const option = document.createElement("option");
                option.value = item.class_id;
                option.textContent = `${item.class_name} - Section ${item.section}`;
                el.appendChild(option);
            });
            if (prevVal) el.value = prevVal;
        });

        const classesBody = document.getElementById("classesTableBody");
        if (classesBody) {
            if (principalClassesCache.length === 0) {
                classesBody.innerHTML = '<tr><td colspan="4" class="empty-state">No classes found.</td></tr>';
            } else {
                classesBody.innerHTML = principalClassesCache.map(c => `
                    <tr>
                        <td>${c.class_id}</td>
                        <td>${escapeHtml(c.class_name)}</td>
                        <td>${escapeHtml(c.section)}</td>
                        <td>
                            <button type="button" class="btn btn-outline-danger btn-sm" onclick="deleteClass(${c.class_id})">Delete</button>
                        </td>
                    </tr>
                `).join("");
            }
        }
    } catch (error) {
        console.error("Class loading error:", error);
    }
}

const addClassForm = document.getElementById("addClassForm");
if (addClassForm) {
    addClassForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const class_name = document.getElementById("new_class_name").value.trim();
        const section = document.getElementById("new_section").value.trim();
        try {
            const res = await apiFetch("/api/principal/add-class", {
                method: "POST",
                body: JSON.stringify({ class_name, section }),
            });
            setStatusMsg("classMessage", res.message, true);
            addClassForm.reset();
            await loadClasses();
            await loadPrincipalOverview();
        } catch (err) {
            setStatusMsg("classMessage", err.message, false);
        }
    });
}

async function deleteClass(classId) {
    if (!confirm("Are you sure you want to delete this class?")) return;
    try {
        const res = await apiFetch(`/api/principal/delete-class/${classId}`, { method: "DELETE" });
        setStatusMsg("classMessage", res.message, true);
        await loadClasses();
        await loadPrincipalOverview();
    } catch (err) {
        alert(err.message);
    }
}

// ==========================================
// 5. STUDENTS MANAGEMENT
// ==========================================

const addStudentForm = document.getElementById("addStudentForm");
if (addStudentForm) {
    addStudentForm.addEventListener("submit", async function (event) {
        event.preventDefault();
        const studentData = {
            student_name: document.getElementById("student_name").value.trim(),
            roll_number: document.getElementById("roll_number").value.trim(),
            class_id: document.getElementById("class_id").value,
            date_of_birth: document.getElementById("date_of_birth").value,
        };
        try {
            const res = await apiFetch("/api/principal/add-student", {
                method: "POST",
                body: JSON.stringify(studentData),
            });
            setStatusMsg("studentMessage", res.message, true);
            addStudentForm.reset();
            await loadStudents();
            await loadPrincipalOverview();
        } catch (err) {
            setStatusMsg("studentMessage", err.message, false);
        }
    });
}

async function loadStudents() {
    const tableBody = document.getElementById("studentsTableBody");
    if (!tableBody && !document.getElementById("parent_student_id")) return;

    const filterClass = document.getElementById("studentClassFilter")?.value || "";
    const url = filterClass
        ? `/api/principal/students?class_id=${encodeURIComponent(filterClass)}`
        : "/api/principal/students";

    try {
        const result = await apiFetch(url);
        principalStudentsCache = result.students || [];
        renderStudentsTable();

        // Populate parent student selectors (only when unfiltered or fetch all)
        if (!filterClass) {
            populateStudentSelects(principalStudentsCache);
        } else {
            const allRes = await apiFetch("/api/principal/students");
            populateStudentSelects(allRes.students || []);
        }
    } catch (error) {
        console.error("Student loading error:", error);
        if (tableBody) {
            tableBody.innerHTML = '<tr><td colspan="6" class="empty-state">Unable to load students.</td></tr>';
        }
    }
}

function populateStudentSelects(students) {
    ["parent_student_id", "link_student_id"].forEach(id => {
        const sel = document.getElementById(id);
        if (!sel) return;
        const prev = sel.value;
        sel.innerHTML = '<option value="">Select Student</option>';
        students.forEach(s => {
            const opt = document.createElement("option");
            opt.value = s.student_id;
            opt.textContent = `${s.student_name} (${s.roll_number}) — ${s.class_name} ${s.section}`;
            sel.appendChild(opt);
        });
        if (prev) sel.value = prev;
    });
}

function renderStudentsTable() {
    const tableBody = document.getElementById("studentsTableBody");
    if (!tableBody) return;

    const search = (document.getElementById("studentSearchInput")?.value || "").trim().toLowerCase();
    const filtered = principalStudentsCache.filter(s =>
        !search ||
        s.student_name.toLowerCase().includes(search) ||
        s.roll_number.toLowerCase().includes(search)
    );

    if (filtered.length === 0) {
        tableBody.innerHTML = '<tr><td colspan="6" class="empty-state">No students found.</td></tr>';
        return;
    }

    tableBody.innerHTML = filtered.map(student => `
        <tr>
            <td>${student.student_id}</td>
            <td>${escapeHtml(student.student_name)}</td>
            <td><strong>${escapeHtml(student.roll_number)}</strong></td>
            <td>${escapeHtml(student.class_name)}</td>
            <td>${escapeHtml(student.section)}</td>
            <td>
                <div class="action-group">
                    <button type="button" class="btn btn-secondary btn-sm" onclick="openEditStudentModal(${student.student_id})">Edit</button>
                    <button type="button" class="btn btn-outline-danger btn-sm" onclick="deleteStudent(${student.student_id})">Delete</button>
                </div>
            </td>
        </tr>
    `).join("");
}

function openEditStudentModal(studentId) {
    const s = principalStudentsCache.find(item => item.student_id === studentId);
    if (!s) return;
    document.getElementById("edit_student_id").value = s.student_id;
    document.getElementById("edit_student_name").value = s.student_name;
    document.getElementById("edit_roll_number").value = s.roll_number;
    document.getElementById("edit_student_class_id").value = s.class_id;
    document.getElementById("edit_date_of_birth").value = s.date_of_birth || "";
    setStatusMsg("editStudentMessage", "", true);
    openModal("editStudentModal");
}

const editStudentForm = document.getElementById("editStudentForm");
if (editStudentForm) {
    editStudentForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const studentId = document.getElementById("edit_student_id").value;
        const payload = {
            student_name: document.getElementById("edit_student_name").value.trim(),
            roll_number: document.getElementById("edit_roll_number").value.trim(),
            class_id: document.getElementById("edit_student_class_id").value,
            date_of_birth: document.getElementById("edit_date_of_birth").value,
        };
        try {
            const res = await apiFetch(`/api/principal/update-student/${studentId}`, {
                method: "PUT",
                body: JSON.stringify(payload),
            });
            setStatusMsg("editStudentMessage", res.message, true);
            closeModal("editStudentModal");
            await loadStudents();
            await loadParents();
        } catch (err) {
            setStatusMsg("editStudentMessage", err.message, false);
        }
    });
}

async function deleteStudent(studentId) {
    if (!confirm("Are you sure you want to delete this student?")) return;
    try {
        const res = await apiFetch(`/api/principal/delete-student/${studentId}`, { method: "DELETE" });
        alert(res.message);
        await loadStudents();
        await loadPrincipalOverview();
    } catch (error) {
        alert(error.message);
    }
}

// ==========================================
// 6. TEACHERS MANAGEMENT & ASSIGNMENTS
// ==========================================

async function loadTeachers() {
    const tbody = document.getElementById("teachersTableBody");
    const assignSel = document.getElementById("assign_teacher_id");
    if (!tbody && !assignSel) return;

    try {
        const res = await apiFetch("/api/principal/teachers");
        principalTeachersCache = res.teachers || [];

        if (assignSel) {
            const prev = assignSel.value;
            assignSel.innerHTML = '<option value="">Select Teacher</option>';
            principalTeachersCache.filter(t => t.is_active).forEach(t => {
                const opt = document.createElement("option");
                opt.value = t.teacher_id;
                opt.textContent = `${t.teacher_name} (${t.subject || "General"})`;
                assignSel.appendChild(opt);
            });
            if (prev) assignSel.value = prev;
        }

        if (tbody) {
            if (principalTeachersCache.length === 0) {
                tbody.innerHTML = '<tr><td colspan="7" class="empty-state">No teachers registered yet.</td></tr>';
                return;
            }
            tbody.innerHTML = principalTeachersCache.map(t => {
                const classesHtml = t.assigned_classes.length
                    ? t.assigned_classes.map(c =>
                        `<span class="chip">${escapeHtml(c.class_name)} ${escapeHtml(c.section)}</span>`
                    ).join(" ")
                    : '<span style="color:#64748b;">None</span>';
                const statusBadge = t.is_active
                    ? '<span class="badge badge-active">Active</span>'
                    : '<span class="badge badge-inactive">Inactive</span>';
                const toggleLabel = t.is_active ? "Deactivate" : "Activate";
                const toggleBtnClass = t.is_active ? "btn-warning" : "btn-success";

                return `
                    <tr>
                        <td><strong>${escapeHtml(t.teacher_name)}</strong></td>
                        <td>${escapeHtml(t.username)}</td>
                        <td>${escapeHtml(t.subject || "—")}</td>
                        <td>${escapeHtml(t.phone || "—")}</td>
                        <td><div class="chip-list">${classesHtml}</div></td>
                        <td>${statusBadge}</td>
                        <td>
                            <div class="action-group">
                                <button type="button" class="btn btn-secondary btn-sm" onclick="openEditTeacherModal(${t.teacher_id})">Edit</button>
                                <button type="button" class="btn ${toggleBtnClass} btn-sm" onclick="toggleTeacherStatus(${t.teacher_id}, ${!t.is_active})">${toggleLabel}</button>
                                <button type="button" class="btn btn-outline-danger btn-sm" onclick="deleteTeacher(${t.teacher_id})">Delete</button>
                            </div>
                        </td>
                    </tr>
                `;
            }).join("");
        }
    } catch (err) {
        console.error("Load teachers error:", err);
    }
}

const addTeacherForm = document.getElementById("addTeacherForm");
if (addTeacherForm) {
    addTeacherForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const payload = {
            teacher_name: document.getElementById("teacher_name").value.trim(),
            username: document.getElementById("teacher_username").value.trim(),
            password: document.getElementById("teacher_password").value,
            subject: document.getElementById("teacher_subject").value.trim(),
            phone: document.getElementById("teacher_phone").value.trim(),
        };
        try {
            const res = await apiFetch("/api/principal/add-teacher", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            setStatusMsg("teacherMessage", res.message, true);
            addTeacherForm.reset();
            await loadTeachers();
            await loadPrincipalOverview();
        } catch (err) {
            setStatusMsg("teacherMessage", err.message, false);
        }
    });
}

function openEditTeacherModal(teacherId) {
    const t = principalTeachersCache.find(item => item.teacher_id === teacherId);
    if (!t) return;
    document.getElementById("edit_teacher_id").value = t.teacher_id;
    document.getElementById("edit_teacher_name").value = t.teacher_name;
    document.getElementById("edit_teacher_subject").value = t.subject || "";
    document.getElementById("edit_teacher_phone").value = t.phone || "";
    document.getElementById("edit_teacher_password").value = "";
    setStatusMsg("editTeacherMessage", "", true);
    openModal("editTeacherModal");
}

const editTeacherForm = document.getElementById("editTeacherForm");
if (editTeacherForm) {
    editTeacherForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const teacherId = document.getElementById("edit_teacher_id").value;
        const payload = {
            teacher_name: document.getElementById("edit_teacher_name").value.trim(),
            subject: document.getElementById("edit_teacher_subject").value.trim(),
            phone: document.getElementById("edit_teacher_phone").value.trim(),
        };
        const pwd = document.getElementById("edit_teacher_password").value;
        if (pwd) payload.password = pwd;

        try {
            const res = await apiFetch(`/api/principal/update-teacher/${teacherId}`, {
                method: "PUT",
                body: JSON.stringify(payload),
            });
            setStatusMsg("editTeacherMessage", res.message, true);
            closeModal("editTeacherModal");
            await loadTeachers();
            await loadAssignments();
        } catch (err) {
            setStatusMsg("editTeacherMessage", err.message, false);
        }
    });
}

async function toggleTeacherStatus(teacherId, newActive) {
    try {
        const res = await apiFetch(`/api/principal/teachers/${teacherId}/status`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: newActive }),
        });
        setStatusMsg("teacherMessage", res.message, true);
        await loadTeachers();
        await loadAssignments();
        await loadPrincipalOverview();
    } catch (err) {
        alert(err.message);
    }
}

async function deleteTeacher(teacherId) {
    if (!confirm("Delete this teacher? (If attendance records exist, deactivation will be required instead.)")) return;
    try {
        const res = await apiFetch(`/api/principal/delete-teacher/${teacherId}`, { method: "DELETE" });
        setStatusMsg("teacherMessage", res.message, true);
        await loadTeachers();
        await loadAssignments();
        await loadPrincipalOverview();
    } catch (err) {
        alert(err.message);
    }
}

async function loadAssignments() {
    const tbody = document.getElementById("assignmentsTableBody");
    if (!tbody) return;
    try {
        const res = await apiFetch("/api/principal/teacher-classes");
        const list = res.assignments || [];
        if (list.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" class="empty-state">No teacher-class assignments yet.</td></tr>';
            return;
        }
        tbody.innerHTML = list.map(a => `
            <tr>
                <td><strong>${escapeHtml(a.teacher_name)}</strong> ${a.teacher_active ? "" : '<span class="badge badge-inactive">Inactive</span>'}</td>
                <td>${escapeHtml(a.subject || "—")}</td>
                <td>${escapeHtml(a.class_name)}</td>
                <td>${escapeHtml(a.section)}</td>
                <td>
                    <button type="button" class="btn btn-outline-danger btn-sm" onclick="unassignTeacher(${a.teacher_id}, ${a.class_id})">Unassign</button>
                </td>
            </tr>
        `).join("");
    } catch (err) {
        console.error("Load assignments error:", err);
    }
}

const assignTeacherForm = document.getElementById("assignTeacherForm");
if (assignTeacherForm) {
    assignTeacherForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const teacher_id = document.getElementById("assign_teacher_id").value;
        const class_id = document.getElementById("assign_class_id").value;
        try {
            const res = await apiFetch("/api/principal/assign-teacher", {
                method: "POST",
                body: JSON.stringify({ teacher_id, class_id }),
            });
            setStatusMsg("assignmentMessage", res.message, true);
            await loadAssignments();
            await loadTeachers();
        } catch (err) {
            setStatusMsg("assignmentMessage", err.message, false);
        }
    });
}

async function unassignTeacher(teacherId, classId) {
    if (!confirm("Remove this teacher from the class?")) return;
    try {
        const res = await apiFetch(`/api/principal/unassign-teacher/${teacherId}/${classId}`, {
            method: "DELETE",
        });
        setStatusMsg("assignmentMessage", res.message, true);
        await loadAssignments();
        await loadTeachers();
    } catch (err) {
        alert(err.message);
    }
}

// ==========================================
// 7. PARENTS MANAGEMENT
// ==========================================

async function loadParents() {
    const tbody = document.getElementById("parentsTableBody");
    const linkParentSel = document.getElementById("link_parent_id");
    if (!tbody && !linkParentSel) return;

    try {
        const res = await apiFetch("/api/principal/parents");
        principalParentsCache = res.parents || [];

        if (linkParentSel) {
            const prev = linkParentSel.value;
            linkParentSel.innerHTML = '<option value="">Select Parent</option>';
            principalParentsCache.forEach(p => {
                const opt = document.createElement("option");
                opt.value = p.parent_id;
                opt.textContent = `${p.parent_name} (${p.username})`;
                linkParentSel.appendChild(opt);
            });
            if (prev) linkParentSel.value = prev;
        }

        if (tbody) {
            if (principalParentsCache.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No parents registered yet.</td></tr>';
                return;
            }
            tbody.innerHTML = principalParentsCache.map(p => {
                const childrenChips = p.students.length
                    ? p.students.map(s => `
                        <span class="chip">
                            ${escapeHtml(s.student_name)} (${escapeHtml(s.roll_number)})
                            <button type="button" title="Unlink" onclick="unlinkParentStudent(${p.parent_id}, ${s.student_id})">&times;</button>
                        </span>
                    `).join("")
                    : '<span style="color:#64748b;">No linked student</span>';

                const badge = p.is_active
                    ? '<span class="badge badge-active">Active</span>'
                    : '<span class="badge badge-inactive">Inactive</span>';
                const btnLabel = p.is_active ? "Deactivate" : "Activate";
                const btnClass = p.is_active ? "btn-warning" : "btn-success";

                return `
                    <tr>
                        <td><strong>${escapeHtml(p.parent_name)}</strong></td>
                        <td>${escapeHtml(p.username)}</td>
                        <td>${escapeHtml(p.phone || "—")}</td>
                        <td><div class="chip-list">${childrenChips}</div></td>
                        <td>${badge}</td>
                        <td>
                            <button type="button" class="btn ${btnClass} btn-sm" onclick="toggleParentStatus(${p.parent_id}, ${!p.is_active})">${btnLabel}</button>
                        </td>
                    </tr>
                `;
            }).join("");
        }
    } catch (err) {
        console.error("Load parents error:", err);
    }
}

const addParentForm = document.getElementById("addParentForm");
if (addParentForm) {
    addParentForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const payload = {
            parent_name: document.getElementById("parent_name").value.trim(),
            username: document.getElementById("parent_username").value.trim(),
            password: document.getElementById("parent_password").value,
            phone: document.getElementById("parent_phone").value.trim(),
            student_id: document.getElementById("parent_student_id").value,
        };
        try {
            const res = await apiFetch("/api/principal/add-parent", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            setStatusMsg("parentMessage", res.message, true);
            addParentForm.reset();
            await loadParents();
            await loadPrincipalOverview();
        } catch (err) {
            setStatusMsg("parentMessage", err.message, false);
        }
    });
}

const linkParentStudentForm = document.getElementById("linkParentStudentForm");
if (linkParentStudentForm) {
    linkParentStudentForm.addEventListener("submit", async function (e) {
        e.preventDefault();
        const parent_id = document.getElementById("link_parent_id").value;
        const student_id = document.getElementById("link_student_id").value;
        try {
            const res = await apiFetch("/api/principal/link-parent-student", {
                method: "POST",
                body: JSON.stringify({ parent_id, student_id }),
            });
            setStatusMsg("linkParentMessage", res.message, true);
            await loadParents();
        } catch (err) {
            setStatusMsg("linkParentMessage", err.message, false);
        }
    });
}

async function unlinkParentStudent(parentId, studentId) {
    if (!confirm("Unlink this student from the parent account?")) return;
    try {
        await apiFetch(`/api/principal/unlink-parent-student/${parentId}/${studentId}`, {
            method: "DELETE",
        });
        await loadParents();
    } catch (err) {
        alert(err.message);
    }
}

async function toggleParentStatus(parentId, newActive) {
    try {
        await apiFetch(`/api/principal/parents/${parentId}/status`, {
            method: "PATCH",
            body: JSON.stringify({ is_active: newActive }),
        });
        await loadParents();
    } catch (err) {
        alert(err.message);
    }
}

// ==========================================
// 8. PRINCIPAL ATTENDANCE, IRREGULAR & NOTIFICATIONS
// ==========================================

async function loadIrregularStudents() {
    const tbody = document.getElementById("irregularStudentsTableBody");
    const ovBody = document.getElementById("overviewIrregularBody");
    if (!tbody && !ovBody) return;

    try {
        const res = await apiFetch("/api/principal/irregular-students");
        const list = res.irregular_students || [];

        if (ovBody) {
            if (list.length === 0) {
                ovBody.innerHTML = '<tr><td colspan="3" class="empty-state">No students below 75% attendance.</td></tr>';
            } else {
                ovBody.innerHTML = list.slice(0, 5).map(s => `
                    <tr>
                        <td><strong>${escapeHtml(s.student_name)}</strong> (${escapeHtml(s.roll_number)})</td>
                        <td>${escapeHtml(s.class_name)} ${escapeHtml(s.section)}</td>
                        <td><span class="badge badge-danger">${s.attendance_percentage}%</span></td>
                    </tr>
                `).join("");
            }
        }

        if (tbody) {
            if (list.length === 0) {
                tbody.innerHTML = '<tr><td colspan="7" class="empty-state">No irregular students below 75%.</td></tr>';
            } else {
                tbody.innerHTML = list.map(s => {
                    const parentsText = s.parents.length
                        ? s.parents.map(p => `${escapeHtml(p.parent_name)}${p.phone ? " (" + escapeHtml(p.phone) + ")" : ""}`).join(", ")
                        : "No parent linked";
                    return `
                        <tr>
                            <td>${escapeHtml(s.roll_number)}</td>
                            <td><strong>${escapeHtml(s.student_name)}</strong></td>
                            <td>${escapeHtml(s.class_name)} - ${escapeHtml(s.section)}</td>
                            <td>${s.present_days}P / ${s.absent_days}A / ${s.late_days}L</td>
                            <td>${s.total_days}</td>
                            <td><span class="badge badge-danger">${s.attendance_percentage}%</span></td>
                            <td>${parentsText}</td>
                        </tr>
                    `;
                }).join("");
            }
        }
    } catch (err) {
        console.error("Load irregular students error:", err);
    }
}

async function loadPrincipalAttendance() {
    const tbody = document.getElementById("principalAttendanceBody");
    if (!tbody) return;

    const params = new URLSearchParams();
    const classId = document.getElementById("attFilterClass")?.value;
    const dateVal = document.getElementById("attFilterDate")?.value;
    const statusVal = document.getElementById("attFilterStatus")?.value;

    if (classId) params.set("class_id", classId);
    if (dateVal) params.set("date", dateVal);
    if (statusVal) params.set("status", statusVal);

    try {
        const res = await apiFetch("/api/principal/attendance?" + params.toString());
        const records = res.records || [];
        if (records.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="empty-state">No attendance records match your filters.</td></tr>';
            return;
        }
        tbody.innerHTML = records.map(r => {
            const badgeClass = `badge-${r.status.toLowerCase()}`;
            return `
                <tr>
                    <td>${escapeHtml(r.attendance_date)}</td>
                    <td>${escapeHtml(r.roll_number)}</td>
                    <td>${escapeHtml(r.student_name)}</td>
                    <td>${escapeHtml(r.class_name)} - ${escapeHtml(r.section)}</td>
                    <td><span class="badge ${badgeClass}">${escapeHtml(r.status)}</span></td>
                    <td>${escapeHtml(r.teacher_name)}</td>
                </tr>
            `;
        }).join("");
    } catch (err) {
        console.error("Load principal attendance error:", err);
    }
}

function resetAttendanceFilter() {
    if (document.getElementById("attFilterClass")) document.getElementById("attFilterClass").value = "";
    if (document.getElementById("attFilterDate")) document.getElementById("attFilterDate").value = "";
    if (document.getElementById("attFilterStatus")) document.getElementById("attFilterStatus").value = "";
    loadPrincipalAttendance();
}

async function loadPrincipalNotifications() {
    const listEl = document.getElementById("principalNotificationsList");
    const ovListEl = document.getElementById("overviewNotificationsList");
    if (!listEl && !ovListEl) return;

    try {
        const res = await apiFetch("/api/principal/notifications");
        const notifs = res.notifications || [];

        const renderItems = (items, showAction) => {
            if (items.length === 0) {
                return '<div class="empty-state">No notifications yet.</div>';
            }
            return items.map(n => `
                <div class="notif-item ${n.is_read ? "" : "unread"}">
                    <div>
                        <div>${escapeHtml(n.message)}</div>
                        <div class="notif-meta">
                            Student: ${escapeHtml(n.student_name)} (${escapeHtml(n.roll_number)}) &bull;
                            ${escapeHtml(n.class_name)} ${escapeHtml(n.section)} &bull;
                            ${n.created_at ? escapeHtml(n.created_at.replace("T", " ").slice(0, 16)) : ""}
                        </div>
                    </div>
                    ${showAction && !n.is_read
                        ? `<button type="button" class="btn btn-secondary btn-sm" onclick="markPrincipalNotificationRead(${n.notification_id})">Mark Read</button>`
                        : ""}
                </div>
            `).join("");
        };

        if (ovListEl) ovListEl.innerHTML = renderItems(notifs.slice(0, 4), false);
        if (listEl) listEl.innerHTML = renderItems(notifs, true);
    } catch (err) {
        console.error("Load notifications error:", err);
    }
}

async function markPrincipalNotificationRead(notifId) {
    try {
        await apiFetch(`/api/principal/notifications/${notifId}/read`, { method: "PATCH" });
        await loadPrincipalNotifications();
        await loadPrincipalOverview();
    } catch (err) {
        alert(err.message);
    }
}

async function markAllPrincipalNotificationsRead() {
    try {
        await apiFetch("/api/principal/notifications/read-all", { method: "PATCH" });
        await loadPrincipalNotifications();
        await loadPrincipalOverview();
    } catch (err) {
        alert(err.message);
    }
}

async function refreshPrincipalDashboard() {
    await Promise.all([
        loadPrincipalOverview(),
        loadClasses(),
        loadStudents(),
        loadTeachers(),
        loadAssignments(),
        loadParents(),
        loadIrregularStudents(),
        loadPrincipalAttendance(),
        loadPrincipalNotifications(),
    ]);
}

// ==========================================
// 9. INITIALIZATION
// ==========================================

function bindSidebarNavigation() {
    document.querySelectorAll(".sidebar-nav button.nav-item[data-section]").forEach(btn => {
        btn.addEventListener("click", () => switchSection(btn.dataset.section));
    });
}

async function initializeDashboard() {
    bindSidebarNavigation();
    await loadCurrentUserInfo();

    // Principal dashboard detection
    if (document.getElementById("studentsTableBody")) {
        await refreshPrincipalDashboard();
    }
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeDashboard);
} else {
    initializeDashboard();
}

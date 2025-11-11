from pathlib import Path


def decode(raw: str) -> str:
    return raw.encode("utf-8").decode("unicode_escape")


BASE_HTML = decode(
    r"""<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8" />
  <title>{{ title or system_name }}</title>
  <link rel="stylesheet" href="{{ url_for('static', filename='style.css') }}">
</head>
<body>
  <header class="global-header">
    <img src="{{ url_for('static', filename='logo-sdpas.svg') }}" alt="{{ system_name }}" class="brand-logo">
  </header>
  <nav class="global-nav">
    <a href="{{ url_for('core.home') }}">\u30db\u30fc\u30e0</a>
    <a href="{{ url_for('applications.list_applications') }}">\u7533\u8acb\u4e00\u89a7</a>
    <a href="{{ url_for('approvals.pending') }}">\u627f\u8a8d\u5f85\u3061</a>
    <a href="{{ url_for('applications.new_application') }}">\u65b0\u898f\u7533\u8acb</a>
    <a href="{{ url_for('masters.projects') }}">\u30d7\u30ed\u30b8\u30a7\u30af\u30c8\u30de\u30b9\u30bf</a>
    <a href="{{ url_for('masters.departments') }}">\u90e8\u9580\u30de\u30b9\u30bf</a>
    <a href="{{ url_for('masters.system_owners') }}">\u30b7\u30b9\u30c6\u30e0\u62c5\u5f53\u8005\u30de\u30b9\u30bf</a>
    <a href="{{ url_for('completed.completed_list') }}">\u627f\u8a8d\u5b8c\u4e86\u4e00\u89a7</a>
    <a href="{{ url_for('core.knowledge') }}">\u30ca\u30ec\u30c3\u30b8</a>
  </nav>
  <main class="page-main">
    {% block content %}{% endblock %}
  </main>
</body>
</html>
"""
)


PROJECTS_HTML = decode(
    r"""{% extends "base.html" %}

{% block content %}
<h1 style="margin:0 0 16px 0; font-size:22px; font-weight:600; color:#0b4f84;">\u30d7\u30ed\u30b8\u30a7\u30af\u30c8\u30de\u30b9\u30bf</h1>
<p id="projectsFeedback" class="hint">\u90e8\u9580\u30de\u30b9\u30bf\u30fb\u30b7\u30b9\u30c6\u30e0\u62c5\u5f53\u8005\u30de\u30b9\u30bf\u306e\u30ec\u30b3\u30fc\u30c9\u3092\u5229\u7528\u3057\u3066\u30d7\u30ed\u30b8\u30a7\u30af\u30c8\u3092\u767b\u9332\u3057\u307e\u3059\u3002</p>

<div class="card">
  <form id="createProjectForm" class="grid" style="gap:12px;">
    <div>
      <label>\u5e74\u5ea6</label>
      <input id="createFiscalYear" placeholder="\u4f8b: 2025\u5e74\u5ea6" required>
    </div>
    <div>
      <label>\u958b\u767a\u533a\u5206</label>
      <select id="createDevType" required>
        <option value="">\u9078\u629e\u3057\u3066\u304f\u3060\u3055\u3044</option>
        <option value="\u958b\u767a">\u958b\u767a</option>
        <option value="\u4fdd\u5b88">\u4fdd\u5b88</option>
        <option value="\u76e3\u67fb">\u76e3\u67fb</option>
      </select>
    </div>
    <div>
      <label>\u30d7\u30ed\u30b8\u30a7\u30af\u30c8\u540d</label>
      <input id="createProjectName" placeholder="\u4f8b: \u9867\u5ba2\u30dd\u30fc\u30bf\u30eb\u5236\u65b0" required>
    </div>
    <div>
      <label>\u30ea\u30ea\u30fc\u30b9\u65e5</label>
      <input id="createReleaseDate" type="date" required>
    </div>
    <div>
      <label>\u5229\u7528\u90e8\u9580\uff08\u8907\u6570\u9078\u629e\u53ef\uff09</label>
      <select id="createDepartments" multiple size="5" required></select>
      <div class="help">Ctrl / Shift \u3092\u4f7f\u3046\u3068\u8907\u6570\u306e\u90e8\u9580\u3092\u9078\u629e\u3067\u304d\u307e\u3059\u3002</div>
    </div>
    <div>
      <label>\u30b7\u30b9\u30c6\u30e0\u62c5\u5f53\u8005</label>
      <select id="createSystemOwner">
        <option value="">\u672a\u9078\u629e</option>
      </select>
      <div class="help"><a href="{{ url_for('masters.system_owners') }}">\u30b7\u30b9\u30c6\u30e0\u62c5\u5f53\u8005\u30de\u30b9\u30bf</a>\u3067\u767b\u9332\u3057\u305f\u62c5\u5f53\u8005\u304b\u3089\u9078\u629e\u3057\u307e\u3059\u3002</div>
    </div>
    <div style="grid-column:1/-1;">
      <label>\u6982\u8981</label>
      <textarea id="createDescription" rows="3" placeholder="\u6a5f\u80fd\u6982\u8981\u3084\u80cc\u666f\u3092\u5165\u529b\u3057\u3066\u304f\u3060\u3055\u3044\u3002"></textarea>
    </div>
    <div style="grid-column:1/-1; text-align:right;">
      <button type="submit" class="btn">\u30d7\u30ed\u30b8\u30a7\u30af\u30c8\u767b\u9332</button>
    </div>
  </form>
</div>

<div class="card">
  <table id="projectsTable" class="table-nowrap">
    <thead>
      <tr>
        <th>\u30b3\u30fc\u30c9</th>
        <th>\u5e74\u5ea6</th>
        <th>\u958b\u767a\u533a\u5206</th>
        <th>\u540d\u79f0</th>
        <th>\u30b7\u30b9\u30c6\u30e0\u62c5\u5f53\u8005</th>
        <th>\u5229\u7528\u90e8\u9580</th>
        <th>\u4f5c\u6210\u65e5</th>
        <th>\u30ea\u30ea\u30fc\u30b9\u65e5</th>
      </tr>
    </thead>
    <tbody></tbody>
  </table>
</div>

<script>
  const projectsApi = "/masters/api/projects";
  const departmentsApi = "/masters/api/departments";
  const ownersApi = "/masters/api/system_owners";
  const feedback = document.getElementById("projectsFeedback");
  const form = document.getElementById("createProjectForm");
  const deptSelect = document.getElementById("createDepartments");
  const ownerSelect = document.getElementById("createSystemOwner");
  const tableBody = document.querySelector("#projectsTable tbody");

  const showMessage = (message, isError = false) => {
    feedback.textContent = message;
    feedback.style.color = isError ? "#dc2626" : "#6b7280";
  };

  const fetchJson = async (url, options) => {
    const res = await fetch(url, options);
    if (!res.ok) {
      let msg = res.statusText;
      try {
        const data = await res.json();
        msg = data.message || msg;
      } catch (_) {}
      throw new Error(msg || "\u901a\u4fe1\u306b\u5931\u6557\u3057\u307e\u3057\u305f\u3002");
    }
    return res.status === 204 ? null : res.json();
  };

  const departmentLabel = (dept) => dept ? `${dept.code} ${dept.name}` : "";

  const populateDepartmentSelect = async () => {
    const departments = await fetchJson(departmentsApi);
    if (!departments.length) {
      deptSelect.innerHTML = '<option value="">\u767b\u9332\u3055\u308c\u3066\u3044\u308b\u90e8\u9580\u304c\u3042\u308a\u307e\u305b\u3093</option>';
      deptSelect.disabled = true;
      return;
    }
    deptSelect.disabled = false;
    deptSelect.innerHTML = departments
      .map((dept) => `<option value="${dept.code}">${departmentLabel(dept)}</option>`)
      .join("");
  };

  const populateOwnerSelect = async () => {
    const owners = await fetchJson(ownersApi);
    ownerSelect.innerHTML = '<option value="">\u672a\u9078\u629e</option>' + owners
      .map((owner) => `<option value="${owner.id}">${owner.entraId} ${owner.name}</option>`)
      .join("");
  };

  const renderProjects = (projects) => {
    tableBody.innerHTML = "";
    if (!projects.length) {
      const row = document.createElement("tr");
      row.innerHTML = '<td colspan="8" style="text-align:center; padding:14px; color:#6b7280;">\u767b\u9332\u6e08\u307f\u306e\u30d7\u30ed\u30b8\u30a7\u30af\u30c8\u306f\u3042\u308a\u307e\u305b\u3093\u3002</td>';
      tableBody.appendChild(row);
      return;
    }

    projects.forEach((project) => {
      const row = document.createElement("tr");
      const ownerName = project.systemOwner ? project.systemOwner.name : (project.owner || "");
      const departments = (project.departments || []).map((dept) => departmentLabel(dept)).join(" / ");
      row.innerHTML = `
        <td><a href="{{ url_for('masters.project_detail') }}?code=${encodeURIComponent(project.code)}">${project.code}</a></td>
        <td>${project.fiscalYear || ""}</td>
        <td>${project.devType || ""}</td>
        <td class="td-truncate" title="${project.name || ""}">${project.name || ""}</td>
        <td class="td-truncate" title="${ownerName}">${ownerName}</td>
        <td class="td-truncate" title="${departments}">${departments}</td>
        <td>${project.createdOn || ""}</td>
        <td>${project.releaseDate || ""}</td>
      `;
      tableBody.appendChild(row);
    });
  };

  const loadProjects = async () => {
    const projects = await fetchJson(projectsApi);
    renderProjects(projects);
    showMessage(`\u30d7\u30ed\u30b8\u30a7\u30af\u30c8 ${projects.length} \u4ef6\u3092\u8aad\u307f\u8fbc\u307f\u307e\u3057\u305f\u3002`);
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const fiscalYear = document.getElementById("createFiscalYear").value.trim();
    const devType = document.getElementById("createDevType").value;
    const name = document.getElementById("createProjectName").value.trim();
    const releaseDate = document.getElementById("createReleaseDate").value;
    const description = document.getElementById("createDescription").value.trim();
    const systemOwnerId = ownerSelect.value ? Number(ownerSelect.value) : null;
    const departmentCodes = Array.from(deptSelect.selectedOptions).map((opt) => opt.value);

    if (!fiscalYear || !devType || !name || !releaseDate || departmentCodes.length === 0) {
      showMessage("\u5e74\u5ea6\u30fb\u958b\u767a\u533a\u5206\u30fb\u540d\u79f0\u30fb\u30ea\u30ea\u30fc\u30b9\u65e5\u30fb\u5229\u7528\u90e8\u9580\u306f\u5fc5\u9808\u3067\u3059\u3002", true);
      return;
    }

    try {
      await fetchJson(projectsApi, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          fiscalYear,
          devType,
          name,
          description,
          releaseDate,
          createdOn: new Date().toISOString().split("T")[0],
          departmentCodes,
          systemOwnerId,
        }),
      });
      form.reset();
      Array.from(deptSelect.options).forEach((option) => option.selected = false);
      await loadProjects();
      showMessage("\u30d7\u30ed\u30b8\u30a7\u30af\u30c8\u3092\u767b\u9332\u3057\u307e\u3057\u305f\u3002");
    } catch (error) {
      showMessage(error.message, true);
    }
  });

  document.addEventListener("DOMContentLoaded", async () => {
    try {
      await Promise.all([populateDepartmentSelect(), populateOwnerSelect()]);
      await loadProjects();
    } catch (error) {
      showMessage(error.message, true);
    }
  });
</script>
{% endblock %}
"""
)

# Due to length, additional templates will be written with similar decode() approach elsewhere in this script.


def write(path: str, content: str) -> None:
    Path(path).write_text(content, encoding="utf-8")


write("templates/base.html", BASE_HTML)
write("templates/projects.html", PROJECTS_HTML)

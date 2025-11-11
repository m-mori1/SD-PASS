// ページ共通のユーティリティ

window.fetchJson = async (url, options = {}) => {
  const response = await fetch(url, options);
  if (!response.ok) {
    let message = response.statusText || "リクエストに失敗しました。";
    try {
      const data = await response.json();
      if (data && data.message) {
        message = data.message;
      }
    } catch (_) {
      // JSON で返らない場合はステータスだけ表示
    }
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  if (response.status === 204) {
    return null;
  }
  return response.json();
};

window.todayISO = () => new Date().toISOString().split("T")[0];

window.exportTableToCSV = (tableSelector, filename) => {
  const rows = [];
  document.querySelectorAll(`${tableSelector} tr`).forEach((tr) => {
    const cols = [...tr.children].map((td) => `"${td.textContent.replace(/"/g, '""')}"`);
    rows.push(cols.join(","));
  });
  const blob = new Blob([rows.join("\n")], { type: "text/csv" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
};
